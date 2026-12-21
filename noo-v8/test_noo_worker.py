"""CPU tests. Put the pilot checkout's third_party/jetlink on PYTHONPATH."""
from __future__ import annotations

import hashlib
from pathlib import Path
import socket
import stat
import struct
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

import numpy as np

import noo_worker as w


class Turn:
  def __init__(self):
    self.arrays = {'state_desire_q': np.zeros((132, 1, 8), 'f4'),
                   'state_feat_q': np.zeros((128, 1, 16384), 'f4'),
                   'view_39': np.zeros((1, 32, 512), 'f2'), 'stock_outputs': np.zeros((1, 22040), 'f4'),
                   'desire': np.zeros(8, 'f4'), 'action_t': np.zeros((1, 2), 'f4'),
                   'traffic_convention': np.zeros((1, 2), 'f4'), 'nav_map': np.zeros((1, 1, 256, 256), 'u1'),
                   'navigation': np.zeros(47, 'f4'), **{k: np.zeros(3, 'f4') for k in w.STATE}}
    self.snapshots = []

  def host_input(self, key):
    return self.arrays[key]

  def run(self):
    a = self.arrays
    self.snapshots.append(tuple(a[k].reshape(len(a[k]), -1)[:, 0].copy() for k in ('state_feat_q', 'state_desire_q', *w.STATE)))
    return {'lateral_values': a['stock_outputs'][0, w.LATERAL] + .1, 'steering_candidate': np.array([[.01]], 'f4'),
            **{'next_'+k: a[k] + 1 for k in w.STATE}}


class Curb:
  def __init__(self):
    self.calls = 0

  def infer(self, feed):
    self.calls += 1
    assert feed['plan_row'].shape == (1, 1412)
    assert feed['navigation'].shape == (1, 47)
    return {'delta_y': -np.linspace(0, .15, 33, dtype=np.float32)[None, :]}


class FeatureQueueTest(unittest.TestCase):
  def test_device_history_shift_and_reset(self):
    from contextlib import ExitStack
    host = np.empty((128, 1, 16384), 'f4')
    q = SimpleNamespace(shape=host.shape, host=host, nbytes=host.nbytes, device_ptr=1 << 24, host_ptr=1 << 25)
    engine = SimpleNamespace(inputs={'state_feat_q': q}, stream=17, graph_exec=42, capture_graph=Mock(return_value=True))
    cuda = Mock()
    scratch = cuda.malloc.return_value = 1 << 26
    with ExitStack() as stack:
      queue = w.FeatureQueue(engine, cuda, stack)
      cuda.graph_exec_destroy.assert_called_once_with(42)
      self.assertIsNone(engine.graph_exec)
      self.assertEqual(engine.gpu_inputs, {'state_feat_q'})
      engine.capture_graph.assert_called_once_with()
      cuda.reset_mock()
      last = np.arange(16384, dtype='f4')
      queue.advance(last)
      np.testing.assert_array_equal(host[-1, 0], last)
      queue.reset()
      step = 65536
      keep = 127 * step
      self.assertEqual(cuda.method_calls, [
        call.memcpy_d2d_async(scratch, q.device_ptr + step, keep, 17),
        call.memcpy_d2d_async(q.device_ptr, scratch, keep, 17),
        call.memcpy_h2d_async(q.device_ptr + keep, q.host_ptr + keep, step, 17),
        call.memset_async(q.device_ptr, q.nbytes, 17), call.stream_sync(17)])
    cuda.free.assert_called_once_with(scratch)


class Worker(unittest.TestCase):
  def setUp(self):
    self.turn, self.curb = Turn(), Curb()
    self.policy = w.Policy(self.turn, self.curb)
    self.packet = w.synthetic()
    self.packed = np.frombuffer(self.packet, '<f4', 64, w.HEADER.size)
    self.stock = np.frombuffer(self.packet, '<f4', 22040, w.STOCK)
    self.stock[[66, 74, 536, 544]] = -3.
    self.stock[917:1412:15] = np.arange(33)
    self.stock[2066:18450] = np.linspace(1, 2, 16384)
    self.packed[0] = .5

  def test_wire_and_pre_inference_taps(self):
    self.assertEqual(len(self.packet), 153960)
    original = bytes(self.packet)
    result = self.policy.run(self.packet)
    self.assertEqual(bytes(self.packet), original)
    self.assertEqual(len(result), 668)
    self.assertEqual(struct.unpack_from('<I', result)[0], 1)
    self.assertEqual(self.curb.calls, 1)
    self.assertTrue(all(not x.any() for x in self.turn.snapshots[0]))
    np.testing.assert_array_equal(self.turn.arrays['view_39'].reshape(-1), self.stock[2066:18450].astype('f2'))
    np.testing.assert_array_equal(self.turn.arrays['state_feat_q'][-1, 0], self.stock[2066:18450])
    np.testing.assert_array_equal(self.turn.arrays['state_desire_q'][-1, 0], self.packed[:8])
    self.assertEqual(self.turn.arrays['nav_map'].sum(), 65536)
    w.HEADER.pack_into(self.packet, 0, 4, w.REQUIRED | 8 | 2)
    self.stock[2066], self.packed[0] = -4., -.2
    self.policy.run(self.packet)
    a = self.turn.snapshots[1]
    self.assertEqual(a[0][-1], 1.)
    self.assertEqual(a[1][-1], .5)
    self.assertTrue(all((x == 1).all() for x in a[2:]))
    self.assertEqual(self.turn.arrays['state_feat_q'][-2, 0, 0], 1.)
    self.assertEqual(self.turn.arrays['state_feat_q'][-1, 0, 0], -4.)
    self.policy.run(original)
    self.assertTrue(all(not x.any() for x in self.turn.snapshots[-1]))

  def test_curb_and_turn_state_are_route_scoped(self):
    for i, route in enumerate((1, 1, 2, 0)):
      w.HEADER.pack_into(self.packet, 0, i, w.REQUIRED | (i == 0))
      self.packed[16] = route
      if not route:
        self.packet[w.PIXELS:w.STOCK] = bytes(65536)
      response = self.policy.run(self.packet)
      self.assertAlmostEqual(float(self.policy.history[0]), (.025, .05, .025, 0.)[i])
    self.assertEqual(self.curb.calls, 3)
    np.testing.assert_array_equal(np.frombuffer(response, '<f4', offset=4), self.stock[w.LATERAL] + .1)

  def test_parity_with_official_noo_host(self):
    from concurrent.futures import ThreadPoolExecutor
    from jetlink import noo_host, parallax_wire as px
    # Only stock/turn/curb inference is synthetic. Reuse the unmodified
    # production policy for route selection, merging and history adjustments.
    self.assertEqual({k: digest for k, (_, digest) in w.PLANS.items()}, noo_host.PLANS)
    ref = object.__new__(noo_host.Policy)
    ref.turn, ref.curb = Turn(), noo_host.Curb(Curb())
    ref.px = SimpleNamespace(prepare=lambda *_: None, reset=lambda: None,
                             reply_prepared=lambda *_: np.zeros(px.REPLY, 'f4'))
    ref.history = np.zeros(1, 'f4')
    ref.reset()
    rng = np.random.default_rng(22)
    wire = np.zeros(px.PIXELS.stop, 'f4')
    with ThreadPoolExecutor(1) as ref.executor, patch.object(px, 'WIRE', px.PIXELS.stop):
      for i in range(48):
        if i == 29:
          ref.reset()
        w.HEADER.pack_into(self.packet, 0, i, w.REQUIRED | int(i in (0, 29)))
        command, route = (10, 10, 15, 10, 0, 10)[i // 8], int(i < 32 or i >= 40)
        self.packed[16:] = 0.
        self.packed[16] = route
        if command:
          self.packed[17 + command] = 1.
          self.packed[-1] = .25
        self.packet[w.PIXELS:w.STOCK] = rng.bytes(65536) if route else bytes(65536)
        self.stock[2062] = rng.uniform(.01, .3)
        self.stock[2066:18450] = rng.normal(size=16384)
        wire[px.SPEED:px.PIXELS.start] = self.packed[12:]
        wire[px.PIXELS] = np.frombuffer(self.packet, '<u2', 32768, w.PIXELS)
        inputs = dict(desire=self.packed[:8], traffic_convention=self.packed[8:10], action_t=self.packed[10:12])
        expected = ref.reply(self.stock, wire, inputs)
        result = np.frombuffer(self.policy.run(self.packet), '<f4', offset=4)
        np.testing.assert_array_equal(expected[w.LATERAL], result)
        for key in ('nav_map', 'navigation', 'stock_outputs', 'view_39', *w.STATE):
          np.testing.assert_array_equal(ref.turn.host_input(key), self.turn.host_input(key))
        np.testing.assert_array_equal(ref.history, self.policy.history)
        self.assertEqual(ref.steer, self.policy.steer)

  def test_sequence(self):
    for frame, flags, accepted in [(8, 68, False), (9, 69, True), (9, 68, False), (8, 68, False),
                                    (0xffffffff, 69, True), (0, 68, True), (1, 67, False),
                                    (1, 5, False), (1, 68 | 16, False)]:
      w.HEADER.pack_into(self.packet, 0, frame, flags)
      if accepted:
        self.policy.run(self.packet)
      else:
        with self.assertRaises(ValueError):
          self.policy.run(self.packet)

  def test_invalid_inputs_and_outputs(self):
    with self.assertRaises(ValueError):
      self.policy.run(self.packet[:-4])
    for arr, idx, bad in [(self.packed, 13, .1), (self.packed, 16, 0.), (self.packed, 12, -1.),
                          (self.stock, -1, np.nan), (self.stock, 0, np.inf)]:
      saved = arr[idx]
      arr[idx] = bad
      with self.assertRaises(ValueError):
        self.policy.run(self.packet)
      arr[idx] = saved
    self.assertEqual(self.turn.snapshots, [])
    self.turn.run = lambda: {'bad': np.array([np.inf])}
    with self.assertRaises(RuntimeError):
      self.policy.run(self.packet)

  def test_bad_engine_layout(self):
    self.turn.arrays['state_feat_q'] = np.zeros(1, 'f4')
    with self.assertRaises(RuntimeError):
      w.Policy(self.turn, self.curb)

  def test_fragmented_handshake_and_frames(self):
    client, server = socket.socketpair()
    def send():
      with server:
        try:
          w.session(server, self.policy)
        except EOFError:
          pass
    thread = threading.Thread(target=send, daemon=True)
    thread.start()
    with client:
      client.settimeout(2)
      for chunk in [w.HELLO[:2], w.HELLO[2:]]:
        client.sendall(chunk)
      reply = bytearray(64)
      w.receive(client, reply)
      self.assertEqual(reply, w.PARALLAX_SHA)
      for chunk in (self.packet[:3], self.packet[3:2013], self.packet[2013:]):
        client.sendall(chunk)
      result = bytearray(668)
      w.receive(client, result)
      self.assertEqual(result[:4], b'\x01\0\0\0')
    thread.join(2)
    self.assertFalse(thread.is_alive())

  def test_plan_ownership_and_digest(self):
    from io import BytesIO
    plan = Path('/opt/ssikssik-noo-v8/plans')
    def info(path):
      return SimpleNamespace(st_mode=stat.S_IFREG | 0o644 if path.suffix == '.plan' else stat.S_IFDIR | 0o755,
                             st_size=1, st_uid=0)
    with patch.object(w, 'PLANS', {'turn': (1, hashlib.sha256(b'x').hexdigest())}):
      with patch.object(Path, 'lstat', info), patch.object(Path, 'open', lambda *_: BytesIO(b'x')):
        w.check_plans(plan)
      with patch.object(Path, 'lstat', info), patch.object(Path, 'open', lambda *_: BytesIO(b'y')):
        with self.assertRaises(ValueError):
          w.check_plans(plan)
      for path in (plan, plan.parent, plan / 'turn.plan'):
        for attr, bad in [('st_mode', stat.S_IFLNK), ('st_mode', info(path).st_mode | 0o020), ('st_uid', 1)]:
          def untrusted(p):
            s = info(p)
            if p == path:
              setattr(s, attr, bad)
            return s
          with patch.object(Path, 'lstat', untrusted), self.assertRaises(ValueError):
            w.check_plans(plan)


if __name__ == '__main__':
  unittest.main()
