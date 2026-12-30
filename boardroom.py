"""Run one Atlas board meeting."""

import argparse
import sys

from agents import BALLOT_ORDER, SEATS, Deal, Meeting, ModelError, ask_ollama, offline
from terminal import Terminal


def run_meeting(screen, loss, model):
    meeting = Meeting()
    screen.show(meeting, "BRIEF", 2.8)
    seats = {seat.role: seat for seat in SEATS}
    for phase, order in (("DEBATE", seats), ("BALLOT", BALLOT_ORDER)):
        final = phase == "BALLOT"
        if final:
            meeting.deal = Deal(loss)
            screen.show(meeting, "UPDATE", 4.0)
        votes = meeting.ballots if final else meeting.opening
        for role in order:
            seat = seats[role]
            if model:
                screen.show(meeting, phase, 0, seat, waiting=True)
                try:
                    votes[role] = ask_ollama(model, seat, meeting, final)
                except ModelError as error:
                    raise ModelError(f"{role} / {phase}: {error}") from error
            else:
                votes[role] = offline(seat, meeting.deal, final)
            screen.show(meeting, phase, 2.8 if final else 3.0, seat)
    screen.show(meeting, "VERDICT", 4.2)
    return meeting


def main():
    parser = argparse.ArgumentParser(description="Five executives. One $12M acquisition.")
    parser.add_argument("--loss", type=int, default=1200, metavar="K",
                        help="lost monthly revenue in thousands of USD (0-2400, default 1200)")
    parser.add_argument("--fast", action="store_true", help="skip playback delays")
    parser.add_argument("--ollama", metavar="MODEL", help="use a local Ollama model for every seat")
    args = parser.parse_args()
    if not 0 <= args.loss <= 2400:
        parser.error("--loss must be between 0 and 2400 (thousands of USD)")
    if args.ollama is not None and (not args.ollama.strip() or not args.ollama.isprintable()):
        parser.error("--ollama requires a printable model name")
    try:
        with Terminal(args.ollama, args.fast) as screen:
            screen.opening()
            run_meeting(screen, args.loss, args.ollama)
    except ModelError as error:
        print(f"Meeting halted at {error}. No resolution.\n"
              f"Replay offline: python boardroom.py --loss {args.loss}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Meeting interrupted.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
