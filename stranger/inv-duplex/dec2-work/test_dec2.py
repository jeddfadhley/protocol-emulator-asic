"""Run with python3 -B stranger/dx/test_dec2.py."""

import random
import unittest

from dec2 import decode
from devices import Answerer, Asker, NO, capture, frame, yes


def good(attempt=0, reply=None, tag=9, data=None):
    request = {"tag": tag, "data": [200, 7] if data is None else data}
    return {"state": "good", "request": request, "try": attempt, "reply": reply}


def invalid(state, reply=None):
    return {"state": state, "request": None, "try": None, "reply": reply}


ASK, RETRY, LAST = [Asker().ask(i, 9, [200, 7]) for i in range(3)]
YES = yes(207, 653)
CORRUPT = Asker().ask(0, 9, [200, 7], flip=4)
OK = {"kind": "yes", "total": 207}
REFUSAL = {"kind": "no"}
BAD = {"kind": "bad"}


class DecoderTests(unittest.TestCase):
    def expect(self, bursts, entries, errors=(), tail=6000):
        self.assertEqual(decode(capture(*bursts, tail=tail)), (entries, list(errors)))

    def test_examples(self):
        for edges, end, expected in [
            ([3000,3500,3660,4000,4160,4260,4420,4760,4860,5020,5240,5580,
              5860,6020,6360,6460,6800,6960,9460,10160,10320,10540,10700,
              10920,11080,11180,11340,11440,11720,11820],
             20000, [good(0, OK)]),
            ([3000,3500,3660,4000,4160,4260,4480,4580,4740,4960,5240,5340,
              5680,5900,6000,6160,6260,6480,8980,9880,10220,10380,10720,10820,
              13820,14320,14540,14640,14860,15020,15240,15340,15500,15720,
              16000,16100,16440,16660,16940,17160,17320,17600,20100,20800,
              20960,21180,21340,21560,21720,21820,22160,22440,22780,23060],
             31000, [invalid("bad-check", REFUSAL), good(1, OK)]),
        ]:
            samples = [1] * end
            for fall, rise in zip(edges[::2], edges[1::2]):
                samples[fall:rise] = [0] * (rise - fall)
            self.assertEqual(decode(samples), (expected, []))

    def test_devices(self):
        rng = random.Random(938)
        for a, b in [(0.975, 1.025), (1.025, 0.975), (1, 1)] + [
                (rng.uniform(.975, 1.025), rng.uniform(.975, 1.025)) for _ in range(5)]:
            asker = Asker(a, rng)
            answerer = Answerer(b, rng)
            bursts, expected = [], []
            for i in range(28):
                data = [rng.randrange(256) for _ in range(i % 7 + 1)]
                if i == 0:
                    data = [0]
                if i == 6:
                    data = [255] * 7
                tag = i % 16
                plan = [("drop", 2500)] * 3 if i == 0 else [
                    (rng.choice(["drop", "damage", "ok"]), rng.randint(1000, 5000))
                    for _ in range(3)]
                if i == 1:
                    plan = [("damage", 2500)] * 3
                parts, outcome = asker.message(tag, data, answerer, plan, 10000)
                bursts.extend(parts)
                for attempt, (action, delay) in enumerate(plan):
                    if action == "damage":
                        expected.append(invalid("bad-check", REFUSAL))
                    elif action == "drop":
                        expected.append(good(attempt, None, tag, data))
                    else:
                        reply = {"kind": "yes", "total": sum(data)}
                        expected.append(good(attempt, reply, tag, data))
                        break
                self.assertEqual(outcome, {"ok": "ok", "damage": "refused",
                                           "drop": "silent"}[action])
            self.expect(bursts, expected, tail=20000)

    def test_wire_limits(self):
        for sign in (-1, 1):
            def limit(runs):
                return [runs[0] + sign * 35] + [n + sign * 20 for n in runs[1:]]
            self.expect([(1, limit(ASK)), (1000, limit(YES))], [good(0, OK)])
            self.expect([(1, limit(CORRUPT)), (5000, limit(NO))],
                        [invalid("bad-check", REFUSAL)])
            self.expect([(1, [500 + sign * 36] + ASK[1:])], [], ["stray"])
            for i in range(1, len(ASK)):
                damaged = ASK.copy()
                damaged[i] += sign * 21
                self.expect([(1, damaged)], [invalid("malformed")], ["malformed"])
            for reply in [YES, NO]:
                for i in range(len(reply)):
                    damaged = reply.copy()
                    damaged[i] += sign * (21 if i else 36)
                    self.expect([(1, ASK), (1000, damaged)], [good(0, BAD)], ["malformed"])

    def test_request_format(self):
        for bad in ([500], ASK[:11], ASK[:-2], ASK + ASK[1:] * 2,
                    [500, 100] + ASK[2:], ASK[:2] + [ASK[1]] + ASK[3:],
                    Asker().ask(3, 9, [200, 7])):
            self.expect([(5, bad), (600, YES)], [invalid("malformed", BAD)],
                        ["malformed", "unallowed"])
        self.expect([(1, Asker().ask(3, 9, [200, 7], flip=-1)), (1000, NO)],
                    [invalid("bad-check", REFUSAL)])

    def test_reply_rules(self):
        for gap, errors in [(600, ["early"]), (999, ["early"]), (1000, []),
                            (5000, []), (5001, ["late"]), (20000, ["late"])]:
            self.expect([(1, ASK), (gap, YES), (2000, RETRY if errors else ASK)],
                        [good(0, OK), good(int(bool(errors)))], errors)
        self.expect([(1, ASK), (600, NO)], [good(0, REFUSAL)], ["early", "unallowed"])
        for bad in ([890], [999], NO[:-2], NO[:-1] + [220], YES + [300, 160],
                    YES[:2] + [YES[1]] + YES[3:]):
            self.expect([(1, ASK), (5001, bad)], [good(0, BAD)], ["late", "malformed"])
        self.expect([(1, ASK), (999, yes(208, 653, damage=True))],
                    [good(0, BAD)], ["early", "reply-check"])
        self.expect([(1, ASK), (5001, yes(4095, 653))],
                    [good(0, {"kind": "yes", "total": 4095})], ["late", "wrong-total"])
        # C = 1023 cannot be right, but it still seeds the check in a YES.
        bad_c = frame(500, [0] * 7 + [3] * 5)
        self.expect([(1, bad_c), (1000, yes(207, 1023))],
                    [invalid("bad-check", OK)], ["unallowed"])
        self.expect([(1, bad_c), (1000, yes(207, 1023, damage=True))],
                    [invalid("bad-check", BAD)], ["reply-check"])
        self.expect([(1, ASK), (2500, YES), (600, NO), (20000, ASK)],
                    [good(0, OK), good()], ["stray"])

    def test_retry_state(self):
        for gap, errors in [(7999, ["gap-short"]), (8000, []), (16000, []),
                            (16001, ["retry-late"])]:
            self.expect([(1, ASK), (gap, RETRY), (8000, LAST), (20000, ASK)],
                        [good(), good(1), good(2), good()], errors)
        self.expect([(1, CORRUPT), (2000, NO), (1999, RETRY)],
                    [invalid("bad-check", REFUSAL), good(1)], ["gap-short"])
        self.expect([(1, ASK), (16001, LAST), (7999, ASK)],
                    [good(), good(2), good()], ["retry-late", "try-order", "gap-short"])
        self.expect([(1, ASK), (8000, [500]), (8000, Asker().ask(2, 8, [200, 7]))],
                    [good(), invalid("malformed"), good(2, tag=8)],
                    ["malformed", "repeat-differs"])
        self.expect([(1, ASK), (8000, Asker().ask(1, 9, [3])),
                     (8000, Asker().ask(2, 9, [3]))],
                    [good(), good(1, data=[3]), good(2, data=[3])], ["repeat-differs"])
        self.expect([(1, RETRY), (1000, yes(207, 573)), (20000, ASK)],
                    [good(1, OK), good()], ["try-order"])
        self.expect([(1, ASK), (1000, YES), (2000, CORRUPT),
                     (8000, Asker().ask(1, 2, [1]))],
                    [good(0, OK), invalid("bad-check"), good(1, tag=2, data=[1])])

    def test_ends(self):
        for idle in ([], [1] * 1000):
            self.assertEqual(decode(idle), ([], []))
        self.expect([(0, [500])], [], ["start-low", "cut"], tail=0)
        self.expect([(0, ASK), (1999, ASK)], [good()], ["start-low", "stray", "gap-short"])
        self.expect([(1, [500])], [], ["cut"], tail=0)
        self.expect([(1, [500])], [invalid("malformed")], ["cut"], tail=1)
        self.expect([(1, ASK), (600, [700])], [good()], ["cut"], tail=0)
        self.expect([(1, ASK), (600, YES)], [good(0, BAD)], ["cut", "early"], tail=599)
        self.expect([(1, ASK), (599, YES)], [invalid("malformed")], ["malformed"])
        self.expect([(1, ASK), (600, RETRY)], [good(), invalid("malformed")],
                    ["cut", "gap-short"], tail=0)
        self.expect([(1, YES)], [], ["cut", "stray"], tail=10)
        self.expect([(1, ASK), (2500, YES)], [good(0, OK)], tail=600)
        for h in (0, 1, 599):
            self.expect([(1, ASK)], [invalid("malformed")], ["cut"], tail=h)
        for h, errors in [(600, ["cut"]), (5000, ["cut"]), (5001, []),
                          (16000, []), (16001, ["retry-late"])]:
            self.expect([(1, ASK)], [good()], errors, tail=h)
        self.expect([(1, CORRUPT), (2000, NO)], [invalid("bad-check", REFUSAL)],
                    ["retry-late"], tail=16001)

    def test_mechanical_damage(self):
        samples = capture((3000, ASK), (2500, YES))
        for begin, end, value in [(3520, 3521, 0), (3660, 4000, 1), (9460, 10160, 1)]:
            damaged = samples.copy()
            damaged[begin:end] = [value] * (end - begin)
            self.assertTrue(decode(damaged)[1])
        self.assertTrue(decode([1 - n for n in samples])[1])
        self.assertTrue(decode(samples[::2])[1])
        self.assertTrue(decode([n for n in samples for _ in range(2)])[1])
        noisy = [1] + [0] * 500 + [1, 0] * 100000 + [1] * 8000
        self.assertEqual(decode(noisy + capture((0, RETRY))),
                         ([invalid("malformed"), good(1)], ["malformed"]))


if __name__ == "__main__":
    unittest.main()
