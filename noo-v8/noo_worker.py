"""Private JetLink V3 sidecar for the official Springbok NOO v8 turn and curb engines."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import ctypes
import hashlib
import os
from pathlib import Path
import socket
import stat
import struct
import time

import numpy as np
from jetlink.noo_math import LATERAL, curb_adjust, direct_adjust, merge

PARALLAX_SHA = b'74830595ed4276e9b897b3a38bb214f93fa58e684e1d1ccd3ee47241813e8be9'
PLANS = {
  'turn': (74379172, '08ab0ace378b356ce5be641ebb69d8a49d21daac6ded7f6a01b7378487c95d17'),
  'curb': (32308, 'bd124ad673fd65e27f062a288253e376b1b76881077120119097f21ee0711aad'),
}
HELLO = b'SSNOOV81'
RESET = 1
REQUIRED = 64 | 4  # NOO v8 and WANT_HIDDEN
ALLOWED = REQUIRED | RESET | 2 | 8  # optional telemetry and preloaded frame
HEADER = struct.Struct('<II')
PIXELS = HEADER.size + 64 * 4
STOCK = PIXELS + 65536
PACKET_BYTES = STOCK + 22040 * 4
STATE = ('state_map_features_q', 'state_navigation_features_q')


def check_plans(directory):
  # No symlink or caller-writable directory may permit a swap before TrtEngine opens the file.
  if not directory.is_absolute() or '..' in directory.parts:
    raise ValueError('An absolute model directory is required')
  for path in (*reversed(directory.parents), directory):
    s = path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != 0 or s.st_mode & 0o022:
      raise ValueError(f'Untrusted directory {path}')
  for name, (size, digest) in PLANS.items():
    path = directory / (name + '.plan')
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid != 0 or s.st_mode & 0o022 or s.st_size != size:
      raise ValueError(f'Untrusted engine {path}')
    h = hashlib.sha256()
    with path.open('rb') as f:
      for block in iter(lambda: f.read(1 << 20), b''):
        h.update(block)
    if h.hexdigest() != digest:
      raise ValueError(f'Unexpected engine digest {path}')


def advance(queue, last):
  # This graph concatenates q[1:] and the frame just consumed. Move in place to
  # avoid allocating another 8 MiB of pinned history on every camera frame.
  stride = queue.strides[0]
  ctypes.memmove(queue.ctypes.data, queue.ctypes.data + stride, queue.nbytes - stride)
  queue[-1].reshape(-1)[:] = last


class Curb:
  def __init__(self, engine):
    self.engine = engine

  def run(self, _, feed):
    dy = self.engine.infer(feed)['delta_y']
    if dy.shape != (1, 33):
      raise RuntimeError('Unexpected NOO curb layout')
    return [dy]


class FeatureQueue:
  """Keep the 8 MiB rolling feature history on device on the turn engine's own stream."""

  def __init__(self, engine, cuda, stack):
    self.cuda = cuda
    self.queue = q = engine.inputs['state_feat_q']
    self.stream = engine.stream
    if q.shape != (128, 1, 16384) or q.host.dtype != np.float32 or q.nbytes != 128 * 16384 * 4:
      raise RuntimeError('Unexpected turn feature queue')
    self.stride = q.host.strides[0]
    self.scratch = cuda.malloc(q.nbytes)
    stack.callback(cuda.free, self.scratch)
    if engine.graph_exec is not None:
      cuda.graph_exec_destroy(engine.graph_exec)
      engine.graph_exec = None
    engine.gpu_inputs = {'state_feat_q'}
    self.reset()
    if not engine.capture_graph():
      raise RuntimeError('NOO turn graph capture failed')

  def reset(self):
    self.cuda.memset_async(self.queue.device_ptr, self.queue.nbytes, self.stream)
    self.cuda.stream_sync(self.stream)

  def advance(self, last):
    # Two disjoint copies avoid overlapping a CUDA memcpy. Transfer only the
    # newly produced camera features. The next inference waits on this stream.
    q = self.queue
    keep = q.nbytes - self.stride
    q.host[-1, 0] = last
    self.cuda.memcpy_d2d_async(self.scratch, q.device_ptr + self.stride, keep, self.stream)
    self.cuda.memcpy_d2d_async(q.device_ptr, self.scratch, keep, self.stream)
    self.cuda.memcpy_h2d_async(q.device_ptr + keep, q.host_ptr + keep, self.stride, self.stream)


class Policy:
  def __init__(self, turn, curb, features=None):
    self.features = features
    self.turn = turn
    self.curb = Curb(curb)
    for key, shape in [('state_feat_q', (128, 1, 16384)), ('state_desire_q', (132, 1, 8))]:
      q = turn.host_input(key)
      if q.dtype != np.float32 or q.shape != shape or not q.flags.c_contiguous:
        raise RuntimeError(f'Unexpected recurrent layout {key}')
    self.history = np.zeros(1, np.float32)
    self.reset()

  def reset(self):
    if self.features is not None:
      self.features.reset()
    else:
      self.turn.host_input('state_feat_q').fill(0)
    for key in (*STATE, 'state_desire_q'):
      self.turn.host_input(key).fill(0)
    self.history.fill(0)
    self.steer = 0.
    self.last_route = self.previous = None

  def run(self, packet):
    if len(packet) != PACKET_BYTES:
      raise ValueError('Invalid packet length')
    frame, flags = HEADER.unpack_from(packet)
    if flags & REQUIRED != REQUIRED or flags & ~ALLOWED:
      raise ValueError('Invalid flags')
    if flags & RESET:
      self.reset()
    elif self.previous is None or not 0 < ((frame - self.previous) & 0xffffffff) < 0x80000000:
      raise ValueError('Missing reset or stale sequence')

    packed = np.frombuffer(packet, '<f4', 64, HEADER.size)
    pixels = np.frombuffer(packet, np.uint8, 65536, PIXELS)
    row = np.frombuffer(packet, '<f4', 22040, STOCK)
    speed, route, command = float(packed[12]), packed[13:17], packed[17:]
    if (not np.isfinite(packed).all() or not np.isfinite(row).all() or speed < 0
        or not ((route >= 0) & (route <= 65535) & (route == np.floor(route))).all()
        or (not route.any() and pixels.any())):
      raise ValueError('Invalid navigation or camera values')
    active = None
    if (np.count_nonzero(command[:-1]) == 1 and max(command[10], command[15]) == 1
        and 0 <= command[-1] <= 1 and route.any() and pixels.any()):
      active = tuple(route), int(np.argmax(command[:-1]))

    inp = self.turn.host_input
    with np.errstate(over='raise', invalid='raise'):
      for name, data in [('desire', packed[:8]), ('traffic_convention', packed[8:10]),
                         ('action_t', packed[10:12]), ('nav_map', pixels), ('navigation', command),
                         ('stock_outputs', row), ('view_39', row[2066:18450])]:
        inp(name).reshape(-1)[:] = data
    out = self.turn.run()
    if not all(np.isfinite(x).all() for x in out.values()):
      raise RuntimeError('Invalid NOO result')
    for key in STATE:
      np.copyto(inp(key), out['next_' + key], casting='same_kind')
    # Match the original pre-inference taps. Both queues below must still
    # contain the previous frame when the turn engine runs.
    if self.features is not None:
      self.features.advance(row[2066:18450])
    else:
      advance(inp('state_feat_q'), row[2066:18450])
    advance(inp('state_desire_q'), packed[:8])
    if self.last_route != active:
      self.steer = 0.
      self.history.fill(0)
    self.last_route = active
    corrected = merge(row, out['lateral_values'])
    corrected = curb_adjust(corrected, command, self.curb if active else None, self.history)
    self.steer = direct_adjust(corrected, speed, self.history[0], float(out['steering_candidate'][0, 0]), self.steer)
    if not np.isfinite(corrected).all():
      raise RuntimeError('Invalid corrected values')
    self.previous = frame
    return struct.pack('<I', frame) + corrected[LATERAL].astype('<f4', copy=False).tobytes()


def load_policy(stack, plans):
  import tensorrt as trt
  from jetlink.server.backends.trt.engine import TrtEngine
  version = tuple(map(int, trt.__version__.split('.')[:3]))
  if version != (10, 3, 0):
    raise RuntimeError(f'Unsupported TensorRT {trt.__version__}')
  engines = {}
  for key in PLANS:
    engine = TrtEngine(str(plans / (key + '.plan')))
    stack.callback(engine.close)
    for binding in engine.inputs.values():
      binding.host.fill(0)
    engine.warm()
    engines[key] = engine
  from jetlink.server.backends.trt import cudart
  features = FeatureQueue(engines['turn'], cudart, stack)
  stack.callback(cudart.stream_sync, engines['turn'].stream)
  return Policy(**engines, features=features)


def receive(conn, buffer):
  rest = memoryview(buffer)
  while rest:
    n = conn.recv_into(rest)
    if not n:
      raise EOFError
    rest = rest[n:]


def session(conn, policy):
  greeting = bytearray(len(HELLO))
  receive(conn, greeting)
  if greeting != HELLO:
    return
  conn.sendall(PARALLAX_SHA)
  # JetLink negotiates before it builds or loads the camera engine. Keep the
  # dedicated local session alive through cold builds and parked idle.
  conn.settimeout(None)
  packet = bytearray(PACKET_BYTES)
  while True:
    receive(conn, packet)
    conn.sendall(policy.run(packet))


def listen(listener, policy):
  while True:
    conn, _ = listener.accept()
    with conn:
      conn.settimeout(2.)
      try:
        session(conn, policy)
      except (EOFError, ConnectionError, socket.timeout, ValueError):
        pass
      finally:
        policy.reset()


def serve(policy):
  # PID 1 owns the socket. Only the root JetLink host can connect.
  if os.environ.get('LISTEN_PID') != str(os.getpid()) or os.environ.get('LISTEN_FDS') != '1':
    raise RuntimeError('Expected a single systemd socket')
  with socket.socket(fileno=3) as listener:
    if (listener.family != socket.AF_UNIX or listener.type != socket.SOCK_STREAM or
        listener.getsockname() != '/run/ssikssik-noo-v8/infer.sock' or not listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN)):
      raise RuntimeError('Unexpected NOO socket')
    listen(listener, policy)


def private_probe(path, policy):
  # The CLI benchmark can only use a private directory belonging to its
  # unprivileged caller. The production server cannot connect to this endpoint.
  uid = os.getuid()
  info = path.parent.lstat()
  if (uid == 0 or uid != os.geteuid() or path != path.resolve() or path.name != 'infer.sock'
      or info.st_uid != uid or not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700):
    raise ValueError('Expected a private benchmark directory')
  with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
    listener.bind(str(path))
    try:
      path.chmod(0o600)
      listener.listen(1)
      listen(listener, policy)
    finally:
      path.unlink(missing_ok=True)


def synthetic():
  packet = bytearray(PACKET_BYTES)
  HEADER.pack_into(packet, 0, 1, REQUIRED | RESET)
  packed = np.frombuffer(packet, '<f4', 64, HEADER.size)
  packed[8:13] = (1., 0., .48, .375, 6.)
  packed[16] = packed[27] = 1.
  packet[PIXELS:STOCK] = bytes([1]) * 65536
  return packet


def main():
  parser = argparse.ArgumentParser()
  parser.add_argument('--plans', type=Path, default=Path('/opt/ssikssik-noo-v8/plans'))
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument('--self-test', action='store_true')
  mode.add_argument('--probe', action='store_true')
  mode.add_argument('--bench-socket', type=Path)
  args = parser.parse_args()
  check_plans(args.plans)
  packet = synthetic()
  if args.self_test:
    stock = np.frombuffer(packet, '<f4', 22040, STOCK)
    trial = np.linspace(0., .25, 166, dtype=np.float32)
    mixed = merge(stock, trial)
    history = np.zeros(1, np.float32)
    command = np.frombuffer(packet, '<f4', 47, HEADER.size + 17 * 4)
    corrected = curb_adjust(mixed, command, None, history)
    direct_adjust(corrected, 6., history[0], 0., 0.)
    if not np.array_equal(corrected[LATERAL], trial) or stock.any() or history.any():
      raise RuntimeError('NOO CPU output layout mismatch')
    print('NOO v8 CPU layout and engine digests OK')
    return
  with ExitStack() as stack:
    policy = load_policy(stack, args.plans)
    start = time.monotonic()
    response = policy.run(packet)
    if len(response) != 668 or not np.isfinite(np.frombuffer(response, '<f4', offset=4)).all():
      raise RuntimeError('NOO GPU probe failed')
    policy.reset()
    print(f'NOO v8 turn and curb probe OK ({1000 * (time.monotonic() - start):.1f} ms)', flush=True)
    if args.bench_socket:
      private_probe(args.bench_socket, policy)
    elif not args.probe:
      serve(policy)


if __name__ == '__main__':
  main()
