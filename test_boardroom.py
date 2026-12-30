import io
import json
import os
import re
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import boardroom
from agents import SEATS, Meeting, Opinion, tally
from terminal import Terminal, frame, headline


def response(vote, reason):
    content = json.dumps({"vote": vote, "reason": reason})
    return io.BytesIO(json.dumps({"message": {"content": content}}).encode())


class BoardroomTests(unittest.TestCase):
    def launch(self, *args, size=(80, 24), tty=True, interrupt=False):
        out, err = io.StringIO(), io.StringIO()
        out.isatty = lambda: tty
        with patch.dict(os.environ, {"TERM": "xterm"}, clear=True), \
             patch("sys.argv", ["boardroom.py", *args]), \
             patch("shutil.get_terminal_size", return_value=os.terminal_size(size)), \
             patch("time.sleep", side_effect=KeyboardInterrupt if interrupt else None) as sleep, \
             redirect_stdout(out), redirect_stderr(err):
            result = boardroom.main()
        self.assertEqual(result, 130 if interrupt else 0, err.getvalue())
        return out.getvalue(), [call.args[0] for call in sleep.call_args_list]

    def test_opening_seats_then_brief(self):
        for width, height in ((80, 24), (108, 32)):
            out, delays = self.launch(size=(width, height))
            self.assertEqual(delays[:6], [0.45] * 5 + [0.7])
            self.assertAlmostEqual(sum(delays[:6]), 2.95)
            self.assertAlmostEqual(sum(delays[6:]), 40)
            frames = out.split("\033[H")[1:]
            self.assertTrue(frames[5].endswith("\033[2J"))
            self.assertIn("BRIEF", frames[6])
            for ready, raw in enumerate(frames[:6]):
                plain = re.sub(r"\033\[[;\d]*[mJ]", "", raw)
                lines = plain.splitlines()
                self.assertLess(len(lines), height)
                self.assertEqual({len(row) for row in lines}, {width - 1})
                self.assertIn(f"{ready}/5", plain)
                self.assertEqual("BOARDROOM READY" in plain, ready == 5)
                seats = [row.split() for row in lines if "▌" in row]
                self.assertEqual(len(seats), len(SEATS))
                for index, seat in enumerate(SEATS):
                    expected = "READY" if index < ready else "WAITING"
                    if index == ready:
                        expected = "INITIALIZING"
                    self.assertEqual(seats[index], ["▌", seat.role, *seat.name.split(), expected])

    def test_opening_skipped_in_fast_and_plain_modes(self):
        for out, delays in (self.launch("--fast"), self.launch(tty=False), self.launch(size=(79, 24))):
            self.assertEqual(delays, [])
            self.assertNotIn("INITIALIZING", out)
            self.assertNotIn("BOARDROOM READY", out)
            self.assertIn("BRIEF", out)
            self.assertIn("VERDICT", out)

    def test_opening_interrupt_restores_cursor(self):
        out, delays = self.launch(interrupt=True)
        self.assertEqual(delays, [0.45])
        self.assertIn("INITIALIZING", out)
        self.assertNotIn("BRIEF", out)
        self.assertTrue(out.endswith("\033[?25h\n"))

    def play(self, loss, model=None):
        output = io.StringIO()
        with redirect_stdout(output), Terminal(model, fast=True) as screen:
            meeting = boardroom.run_meeting(screen, loss, model)
        return meeting, output.getvalue()

    def test_customer_loss_swings_the_majority(self):
        meeting, transcript = self.play(1200)
        self.assertEqual((meeting.deal.cash, meeting.deal.burn, meeting.deal.runway), (24000, 2400, 10))
        self.assertEqual(tally(meeting.opening), (4, 1))
        self.assertEqual(tally(meeting.ballots), (2, 3))
        flips = {role for role, vote in meeting.ballots.items() if vote.vote != meeting.opening[role].vote}
        self.assertEqual(flips, {"CEO", "COO"})
        self.assertIn("MOTION REJECTED", transcript)
        self.assertNotIn("\033", transcript)

    def test_debate_shows_only_the_previous_speaker_when_space_allows(self):
        meeting = Meeting()
        first, second, third = SEATS[:3]

        def debate(seat, waiting=False, size=(108, 32)):
            message = headline(meeting, "DEBATE", seat, waiting)
            raw = frame(meeting, "DEBATE", seat, message, "OLLAMA", *size, 1, waiting)
            text = re.sub(r"\033\[[;\d]*[mH]", "", raw)
            self.assertLess(max(map(len, text.splitlines())), size[0])
            return text

        meeting.opening[first.role] = Opinion("YES", "Launch early.")
        self.assertEqual(debate(first).count("Launch early."), 1)
        self.assertNotIn("Launch early.", debate(second, waiting=True))
        meeting.opening[second.role] = Opinion("YES", "Build costs " + "a lot " * 23)
        self.assertIn("Launch early.", debate(second))
        meeting.opening[third.role] = Opinion("NO", "Cash is finite.")
        wide = debate(third)
        self.assertIn("Build costs", wide)
        self.assertIn("…", wide)
        self.assertNotIn("Launch early.", wide)
        self.assertNotIn("Build costs", debate(third, size=(80, 24)))

    def test_only_revealed_votes_flip_and_majorities_are_compared(self):
        def dashboard(loss):
            raw, _ = self.launch("--fast", "--loss", str(loss), size=(108, 32))
            return [re.sub(r"\033\[[;\d]*m", "", page) for page in raw.split("\033[H")[1:]]

        pages = dashboard(1200)
        self.assertIn("$1.2M  →  $2.4M/mo", pages[6])
        self.assertIn("20.0  →  10.0 mo", pages[6])
        for page in pages[:9]:
            self.assertNotIn("FLIP", page)
        self.assertIn("1 FLIP", pages[9])
        self.assertNotIn("Ava Chen   FLIP", pages[9])
        self.assertIn("2 FLIPS", pages[11])
        self.assertIn("MAJORITY FLIPPED", pages[-1])
        self.assertIn("NEXT ACTION", pages[-1])
        close_vote = dashboard(514)[-1]
        self.assertIn("1 FLIP", close_vote)
        self.assertIn("MAJORITY HELD", close_vote)
        renewal = dashboard(0)[-1]
        self.assertNotIn("FLIP", renewal)
        self.assertIn("MOTION APPROVED", renewal)

    def test_renewal_and_precise_runway_boundary(self):
        renewed, text = self.play(0)
        self.assertIn("RENEWAL SIGNED", text)
        self.assertEqual(renewed.deal.runway, 20)
        self.assertEqual(tally(renewed.ballots), (4, 1))
        for loss, yes in ((514, 3), (515, 2), (2400, 0)):
            with self.subTest(loss=loss):
                meeting, _ = self.play(loss)
                self.assertEqual(tally(meeting.ballots), (yes, 5 - yes))
                self.assertEqual(meeting.resolution[0], "APPROVED" if yes >= 3 else "REJECTED")

    def test_model_sees_debate_and_revised_forecast_and_controls_votes(self):
        requests = []

        def answer(request, timeout):
            self.assertGreater(timeout, 0)
            requests.append(json.loads(request.data))
            return response("YES", f"Argument number {len(requests)}.")

        with patch("agents.urlopen", side_effect=answer):
            meeting, text = self.play(1200, "local")
        self.assertEqual(len(requests), 10)
        self.assertEqual(len({req["messages"][0]["content"] for req in requests}), len(SEATS))
        self.assertIn("Argument number 1.", requests[1]["messages"][1]["content"])
        for req in requests[5:]:
            prompt = req["messages"][1]["content"]
            self.assertIn("Argument number 5.", prompt)
            self.assertIn("Runway 10.0 months", prompt)
            self.assertIn("You voted YES", prompt)
            self.assertNotIn("Argument number 6.", prompt)
        self.assertEqual(tally(meeting.ballots), (5, 0))
        self.assertIn("MOTION APPROVED", text)

    def test_failed_model_never_completes_a_vote(self):
        for failure in (response("MAYBE", "Unclear"), response("NO", "\033[2J"),
                        io.BytesIO(b"invalid"), TimeoutError("timed out")):
            out, err = io.StringIO(), io.StringIO()
            with patch("agents.urlopen", side_effect=[response("YES", "Buy."), failure]), \
                 patch("sys.argv", ["boardroom.py", "--ollama", "local"]), \
                 redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(boardroom.main(), 1)
            self.assertIn("CTO / DEBATE", err.getvalue())
            self.assertIn("Replay offline", err.getvalue())
            self.assertNotIn("VERDICT", out.getvalue())

    def test_dashboard_fits_and_restores_cursor(self):
        for width, height in ((80, 24), (100, 28), (108, 32), (120, 30)):
            out = io.StringIO()
            out.isatty = lambda: True
            with patch.dict(os.environ, {"TERM": "xterm"}, clear=True), redirect_stdout(out), \
                 patch("shutil.get_terminal_size", return_value=(width, height)), \
                 patch("time.sleep") as sleep, Terminal(None, fast=False) as screen:
                boardroom.run_meeting(screen, 1200, None)
            self.assertAlmostEqual(sum(call.args[0] for call in sleep.call_args_list), 40)
            self.assertTrue(out.getvalue().endswith("\033[?25h\n"))
            for frame in out.getvalue().split("\033[H")[1:]:
                lines = re.sub(r"\033\[[?;\d]*[mh]", "", frame).splitlines()
                self.assertLess(len(lines), height)
                self.assertLess(max(map(len, lines)), width)

    def test_keyboard_interrupt_restores_cursor(self):
        out = io.StringIO()
        out.isatty = lambda: True
        with patch.dict(os.environ, {"TERM": "xterm"}, clear=True), redirect_stdout(out), \
             patch("shutil.get_terminal_size", return_value=(80, 24)), \
             patch("time.sleep", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt), \
             Terminal(None, fast=False) as screen:
            boardroom.run_meeting(screen, 0, None)
        self.assertTrue(out.getvalue().endswith("\033[?25h\n"))
