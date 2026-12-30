"""A fixed-height truecolor dashboard and a plain, pipe-friendly transcript."""

import os
import re
import shutil
import sys
import textwrap
import time

from agents import SEATS, Deal, meets_floor, money, tally


BG, PANEL, HEADER, ACTIVE = "9;14;24", "16;25;40", "25;38;58", "35;52;73"
WHITE, MUTED, TRACK = "232;242;255", "146;168;192", "46;64;85"
MINT, RED, GOLD, BLUE = "76;244;188", "255;99;110", "255;199;90", "123;193;255"
COLORS = {"CEO": MINT, "CTO": BLUE, "CFO": GOLD,
          "CRO": "230;146;255", "COO": "255;153;95"}
PHASES = ("BRIEF", "DEBATE", "UPDATE", "BALLOT", "VERDICT")
LOGO_COLORS = ("168;255;223", MINT, "59;221;186", "51;200;184")
LOGO = (
    "████▄ ▄███▄ ▄███▄ ████▄ ████▄ ████▄ ▄███▄ ▄███▄ ██▄ ▄██",
    "██▄█▀ ██ ██ ██ ██ ██ ██ ██ ██ ██ ██ ██ ██ ██ ██ ██▀█▀██",
    "██ ▀█ ██ ██ █████ ████▀ ██ ██ ████▀ ██ ██ ██ ██ ██   ██",
    "████▀ ▀███▀ ██ ██ ██ ▀█ ████▀ ██ ▀█ ▀███▀ ▀███▀ ██   ██",
)
DIGITS = (
    ("█▀▀█", "█  █", "█▄▄█"), (" ▄█ ", "  █ ", " ▄█▄"),
    ("▀▀▀█", "█▀▀▀", "█▄▄▄"), ("▀▀▀█", " ▀▀█", "▄▄▄█"),
    ("█  █", "█▄▄█", "   █"), ("█▀▀▀", "▀▀▀█", "▄▄▄█"),
)


def ink(value, color=WHITE):
    return f"\033[38;2;{color}m{value}"


def line(width, left="", right="", bg=PANEL):
    used = len(re.sub(r"\x1b\[[\d;]+m", "", left + right))
    gap = " " * (width - used - 2)
    return f"\033[48;2;{bg}m {left}{gap}{right} "


def meter(width, fraction, color):
    filled = round(width * min(1, fraction))
    return ink("━" * filled, color) + ink("━" * (width - filled), TRACK)


def render(rows, width, columns):
    pad = " " * ((columns - width - 1) // 2)
    return "\033[H" + "\r\n".join(f"\033[48;2;{BG}m{pad}{row}\033[48;2;{BG}m{pad}" for row in rows) + "\033[0m"


def opening_frame(ready, columns, lines):
    width = len(LOGO[0]) + 2
    blank = line(width, bg=BG)
    rows = [line(width, ink(logo, color), bg=BG) for logo, color in zip(LOGO, LOGO_COLORS)]
    rows.append(blank)
    for index, seat in enumerate(SEATS):
        color = COLORS[seat.role]
        label = f"▌ {seat.role}   "
        if index == ready:
            rows.append(line(width, ink(label + seat.name, BG), ink("INITIALIZING", BG), color))
        elif index < ready:
            rows.append(line(width, ink(label, color) + ink(seat.name), ink("READY", MINT)))
        else:
            rows.append(line(width, ink(label + seat.name, MUTED), ink("WAITING", MUTED)))
    total = len(SEATS)
    complete = ready == total
    title = ink("BOARDROOM READY", MINT) if complete else ink("EXECUTIVE SEATS", MUTED)
    rows.extend([blank, line(width, title, ink(f"{ready}/{total}"), BG),
                 line(width, meter(width - 2, ready / total, MINT), bg=BG)])
    space = lines - 1 - len(rows)
    return render([blank] * (space // 2) + rows + [blank] * (space - space // 2), width, columns)


def vote_label(vote):
    return ink(f"{vote:>3}", {"YES": MINT, "NO": RED}.get(vote, MUTED))


def changed_seats(meeting):
    return [role for role, vote in meeting.ballots.items() if meeting.opening[role].vote != vote.vote]


def ledger(width, meeting, active, tall):
    changed = changed_seats(meeting)
    rows = [line(width, ink("EXECUTIVES"), ink("LEAN   VOTE", MUTED), HEADER)]
    if tall:
        rows.append(line(width))
    for seat in SEATS:
        role = seat.role
        lean = meeting.opening.get(role)
        vote = meeting.ballots.get(role)
        marker = "▶" if active == seat else "▌"
        name = ink(f"{marker} {role}  ", COLORS[role]) + ink(seat.name)
        if role in changed and width >= 40:
            name += ink("   FLIP", GOLD)
        arrow = ink("  →  ", GOLD) if role in changed else ink("  │  ", TRACK)
        votes = vote_label(lean.vote if lean else "-") + arrow + vote_label(vote.vote if vote else "-")
        rows.append(line(width, name, votes, ACTIVE if active == seat else PANEL))
    if tall:
        rows.append(line(width))
    summary = "1 FLIP" if len(changed) == 1 else f"{len(changed)} FLIPS"
    rows.append(line(width, ink("5 SEATS   /   3 TO PASS", MUTED), ink(summary, GOLD) if changed else "", HEADER))
    return rows


def forecast(width, deal, phase, tall, progress):
    revised = phase in ("UPDATE", "BALLOT", "VERDICT")
    rows = [line(width, ink("POST-DEAL CASH FLOW"), ink("REVISED" if revised else "BASE CASE", MUTED), HEADER)]
    if tall:
        rows.append(line(width))
    before = Deal()
    metrics = (
        ("CASH", money(deal.reserves), money(deal.cash), deal.cash / deal.reserves, BLUE),
        ("NET BURN", money(before.burn), f"{money(deal.burn)}/mo", deal.burn / 3600, GOLD),
        ("RUNWAY", f"{before.runway:.1f}", f"{deal.runway:.1f} mo", deal.runway / 24, RED if deal.loss else MINT),
    )
    for label, old, value, ratio, tone in metrics:
        prior = ink(f"{old}  →  ", MUTED) if revised or label == "CASH" else ""
        rows.append(line(width, ink(label), prior + ink(value, tone)))
        cells = width - 2
        filled = round(cells * ratio * progress)
        rows.append(line(width, ink("▀" * filled, tone) + ink("▀" * (cells - filled), TRACK)))
    if tall:
        rows.append(line(width))
    return rows


def counts(width, meeting, phase, tall):
    final = phase in ("BALLOT", "VERDICT")
    yes, no = tally(meeting.ballots if final else meeting.opening)
    title = "FINAL VOTE" if phase == "VERDICT" else "BALLOT" if final else "OPENING LEAN"
    rows = [line(width, ink(title), ink(f"{yes + no} / 5", MUTED), HEADER)]
    if tall:
        rows.append(line(width))
    half = (width - 3) // 2
    other = width - 3 - half
    for y, n in zip(("YES", *DIGITS[yes]), ("NO", *DIGITS[no])):
        rows.append(line(width, ink(y.center(half), MINT) + ink("│", TRACK) + ink(n.center(other), RED)))
    if tall:
        rows.append(line(width))
    span, extra = divmod(width - 6, len(SEATS))
    colors = [MINT] * yes + [TRACK] * (len(SEATS) - yes - no) + [RED] * no
    blocks = [ink("█" * (span + (i < extra)), color) for i, color in enumerate(colors)]
    rows.append(line(width, " ".join(blocks)))
    rows.append(line(width))
    return rows


def headline(meeting, phase, seat, waiting):
    if phase == "BRIEF":
        return "THE MOTION", "Pay $12M for Kite's routing engine? Our rival ships in six months. Building our own takes eighteen.", MINT
    if phase == "UPDATE":
        if meeting.deal.loss:
            return "CUSTOMER LOST", "Our largest customer just walked. Recheck the cash forecast before casting your final vote.", RED
        return "RENEWAL SIGNED", "Our largest customer has renewed. The original forecast holds. Time for the final vote.", MINT
    if phase == "VERDICT":
        result, action = meeting.resolution
        return f"MOTION {result}", action, MINT if result == "APPROVED" else RED
    role = seat.role
    if waiting:
        return f"{role}  /  {seat.name}", f"Waiting for {role} to respond via Ollama ...", COLORS[role]
    opening = meeting.opening[role]
    if phase == "DEBATE":
        return f"{role}  /  {seat.name}  /  {opening.vote}", opening.reason, COLORS[role]
    final = meeting.ballots[role]
    return f"{role}  /  {seat.name}  /  {opening.vote} -> {final.vote}", final.reason, COLORS[role]


def ribbon(meeting, phase, width):
    deal = meeting.deal
    if phase == "VERDICT":
        result, _ = meeting.resolution
        lean_yes, lean_no = tally(meeting.opening)
        yes, no = tally(meeting.ballots)
        flipped = (lean_yes > lean_no) != (yes > no)
        outcome = "MAJORITY FLIPPED" if flipped else "MAJORITY HELD"
        return line(width, ink(f"MOTION {result}   /   {yes} YES   {no} NO", BG), ink(outcome, BG),
                    MINT if yes > no else RED)
    if phase in ("BRIEF", "DEBATE"):
        return line(width, ink("ACQUIRE KITE   /   $12M CASH", BG), ink("BUY IN 2 MONTHS   VS   BUILD IN 18", BG), MINT)
    before = Deal().runway
    event = f"CLIENT LOST   /   -{money(deal.loss)} PER MONTH" if deal.loss else "RENEWAL   /   NO REVENUE LOST"
    return line(width, ink(event, BG), ink(f"RUNWAY   {before:.1f}  →  {deal.runway:.1f} MO", BG),
                RED if deal.loss else MINT)


def takeaway(meeting, seat, phase):
    if seat:
        passed = meets_floor(seat, meeting.deal)
        return (f"{seat.role} RUNWAY FLOOR   {seat.floor} MO",
                ink("MET" if passed else "BELOW", MINT if passed else RED))
    if phase == "UPDATE":
        return "MONTHLY NET BURN", ink(f"$1.2M  →  {money(meeting.deal.burn)}", GOLD)
    if phase == "VERDICT":
        before, after = tally(meeting.opening), tally(meeting.ballots)
        return "LEAN  →  VOTE", ink(f"{before[0]}:{before[1]}  →  {after[0]}:{after[1]}")
    return "CASH AFTER CLOSE", ink("$36M  -  $12M  =  $24M", BLUE)


def speaker_panel(width, meeting, phase, seat, message, tall, progress, waiting):
    title, body, color = message
    if phase == "VERDICT":
        title = "NEXT ACTION"
    activity = ""
    if seat:
        if waiting:
            activity = "THINKING"
        elif phase == "DEBATE":
            activity = "ON AIR"
        elif seat.role in changed_seats(meeting):
            activity = "FLIPPED"
    rows = [line(width, ink(title, BG), ink(activity, BG), color)]
    span = width - 6
    parts = textwrap.wrap(body, span)
    if len(parts) > 5:
        parts = [body[i:i + span] for i in range(0, len(body), span)]
    if tall:
        rows.append(line(width))
    visible = round(len(body) * progress)
    for part in parts:
        rows.append(line(width, ink("▌  ", color) + ink(part[:max(visible, 0)])))
        visible -= len(part)

    space = (8 if tall else 6) - len(rows)
    context = []
    if phase == "DEBATE" and not waiting and width >= 60 and space >= 2:
        order = list(meeting.opening)
        index = order.index(seat.role)
        if index:
            prior = order[index - 1]
            quote = textwrap.wrap(meeting.opening[prior].reason, width - 10,
                                  max_lines=min(2, space - 1), placeholder="…")
            for i, part in enumerate(quote):
                prefix = f"{prior}  │  " if i == 0 else "     │  "
                context.append(line(width, ink(prefix, COLORS[prior]) + ink(part, MUTED)))
    elif phase == "VERDICT":
        changed = changed_seats(meeting)
        if changed:
            context.append(line(width, ink("SWITCHED VOTES   ", MUTED) + ink(" / ".join(changed), GOLD)))
    rows.extend(line(width) for _ in range(space - len(context)))
    rows.extend(context)
    label, value = takeaway(meeting, seat, phase)
    rows.append(line(width, ink(label, MUTED), value, HEADER))
    return rows


def frame(meeting, phase, seat, message, mode, columns, lines, progress, waiting=False):
    logo_fits = columns >= 100 and lines >= 28
    tall = lines >= (32 if logo_fits else 28)
    width = min(columns - 5, 104)
    rows = []
    if logo_fits:
        tags = (ink("EXECUTIVE SESSION", MUTED), ink("ATLAS   ×   KITE"),
                ink("M&A  /  $12M OFFER", GOLD), ink("●  ", MINT) + ink(mode, MUTED))
        for logo, tag, color in zip(LOGO, tags, LOGO_COLORS):
            rows.append(line(width, ink(logo, color), tag, BG))
        rows.append(line(width, bg=BG))
    else:
        rows.append(line(width, ink("BOARDROOM", MINT) + ink("   /   ATLAS x KITE"), ink(mode, MUTED), BG))
    nav = ""
    stage = PHASES.index(phase)
    for i, step in enumerate(PHASES):
        size = width // 5 + (i < width % 5)
        current = step == phase
        accent = RED if step == "UPDATE" and meeting.deal.loss else MINT
        if current:
            nav += line(size, ink(("▶ " + step).center(size - 2), BG), bg=accent)
        else:
            nav += line(size, ink(step.center(size - 2), accent if i < stage else MUTED), bg=HEADER)
    rows.extend([nav, line(width, bg=BG)])

    def pair(left, right):
        rows.extend(a + line(2, bg=BG) + b for a, b in zip(left, right, strict=True))

    right = width // 3
    speech = speaker_panel(width - right - 2, meeting, phase, seat, message, tall, progress, waiting)
    pair(speech, counts(right, meeting, phase, tall))
    rows.extend([line(width, bg=BG), ribbon(meeting, phase, width), line(width, bg=BG)])
    left = width * 47 // 100
    pulse = progress if phase in ("BRIEF", "UPDATE") else 1
    pair(ledger(left, meeting, seat, tall), forecast(width - left - 2, meeting.deal, phase, tall, pulse))
    rows.append(line(width, bg=BG))
    rows.append(line(width, ink("ATLAS  /  BOARD MINUTES", MUTED), ink("CTRL+C  EXIT", MUTED), BG))
    return render(rows, width, columns)


class Terminal:
    def __init__(self, model, fast):
        self.mode = "OLLAMA  /  " + model[:22] if model else "OFFLINE  /  RULES"
        self.fast = fast
        self.columns, self.lines = shutil.get_terminal_size()
        self.ansi = (sys.stdout.isatty() and self.columns >= 80 and self.lines >= 24
                     and os.environ.get("TERM") != "dumb" and "NO_COLOR" not in os.environ)
        self.restore_mode = None

    def __enter__(self):
        if self.ansi:
            if os.name == "nt":
                import ctypes
                kernel = ctypes.windll.kernel32
                handle = kernel.GetStdHandle(-11)
                mode = ctypes.c_ulong()
                if kernel.GetConsoleMode(handle, ctypes.byref(mode)):
                    kernel.SetConsoleMode(handle, mode.value | 4)
                    self.restore_mode = lambda: kernel.SetConsoleMode(handle, mode.value)
            sys.stdout.write("\033[?25l\033[2J")
        else:
            print(f"BOARDROOM  /  ATLAS x KITE  /  {self.mode}")
        return self

    def __exit__(self, *exc):
        if self.ansi:
            sys.stdout.write("\033[0m\033[?25h\n")
            sys.stdout.flush()
            if self.restore_mode:
                self.restore_mode()

    def opening(self):
        if self.fast or not self.ansi:
            return
        for ready in range(len(SEATS) + 1):
            sys.stdout.write(opening_frame(ready, self.columns, self.lines))
            sys.stdout.flush()
            time.sleep(0.7 if ready == len(SEATS) else 0.45)
        sys.stdout.write("\033[2J")

    def show(self, meeting, phase, seconds, seat=None, waiting=False):
        message = headline(meeting, phase, seat, waiting)
        if not self.ansi:
            if phase in ("BRIEF", "UPDATE"):
                revenue = money(meeting.deal.loss) if meeting.deal.loss else "$0"
                print(f"\n{meeting.deal.summary()} | Lost revenue {revenue}/mo")
            print(f"{phase}  /  {message[0]}\n  {message[1]}", flush=True)
            if phase == "VERDICT":
                for label, votes in (("Opening", meeting.opening), ("Final", meeting.ballots)):
                    yes, no = tally(votes)
                    print(f"{label}  /  {yes} YES  {no} NO")
            return
        frames = 1 if self.fast or waiting else 12
        for index in range(1, frames + 1):
            sys.stdout.write(frame(meeting, phase, seat, message, self.mode,
                                   self.columns, self.lines, index / frames, waiting))
            sys.stdout.flush()
            if index < frames:
                time.sleep(0.04)
        if not self.fast and not waiting:
            time.sleep(seconds - (frames - 1) * 0.04)
