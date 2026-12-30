"""The Kite acquisition. All monetary inputs are in thousands of USD."""

from dataclasses import dataclass, field
from http.client import HTTPException
import json
from urllib.request import Request, urlopen


def money(thousands):
    if thousands % 100:
        return f"${thousands:,}k"
    return f"${thousands / 1000:g}M"


@dataclass(frozen=True)
class Deal:
    loss: int = 0
    reserves: int = 36_000
    price: int = 12_000
    base_burn: int = 1_200

    @property
    def cash(self):
        return self.reserves - self.price

    @property
    def burn(self):
        return self.base_burn + self.loss

    @property
    def runway(self):
        return self.cash / self.burn

    def summary(self):
        return (f"Cash {money(self.cash)} | Burn {money(self.burn)}/mo | "
                f"Runway {self.runway:.1f} months")


@dataclass(frozen=True)
class Executive:
    role: str
    name: str
    mandate: str
    floor: int
    opening: str
    support: str
    oppose: str


SEATS = (
    Executive("CEO", "Ava Chen", "Beat our rival to launch while protecting the company.", 15,
              "Our rival ships in six months. With Kite we ship in two.",
              "We can launch first and still fund the next product cycle.",
              "Speed means nothing if we run out of cash. License the engine instead."),
    Executive("CTO", "Eli Park", "Compare buying the routing engine with building it.", 9,
              "Ava, two months gets us the API. Building that engine ourselves takes eighteen.",
              "We still have time to integrate. I won't spend eighteen months rebuilding Kite.",
              "We can't fund testing and rollout. Negotiate access to the API."),
    Executive("CFO", "Iris Shah", "Protect liquidity without assuming a new funding round.", 24,
              "Eli, saved engineering time won't cover payroll. I want two years of cash.",
              "Two years of cash covers payroll even if we raise nothing.",
              "We're short of two years of cash. Keep the $12M in the bank."),
    Executive("CRO", "Max Cruz", "Win three prospects that need routing this year.", 10,
              "Iris, three deals hinge on routing. Guard every dollar and we lose all three.",
              "Give sales ten months. One routing contract could pay for the rollout.",
              "The sales cycle is longer than our cash lasts. Get a signed order first."),
    Executive("COO", "Zoe Ellis", "Keep a buffer for migrating both customer bases.", 14,
              "Max, prospects aren't contracts. I need fourteen months to move every customer.",
              "We can stagger the migrations and keep both support desks staffed.",
              "We'd run out of cash mid-migration. Pilot Kite with one customer first."),
)
BALLOT_ORDER = ("CFO", "CTO", "COO", "CRO", "CEO")


@dataclass(frozen=True)
class Opinion:
    vote: str
    reason: str


@dataclass
class Meeting:
    deal: Deal = field(default_factory=Deal)
    opening: dict[str, Opinion] = field(default_factory=dict)
    ballots: dict[str, Opinion] = field(default_factory=dict)

    @property
    def resolution(self):
        yes, no = tally(self.ballots)
        if yes + no != len(SEATS):
            raise ValueError("The ballot is incomplete.")
        if yes > no:
            return "APPROVED", "Authorize the $12M offer. Start the integration with one pilot customer."
        return "REJECTED", "Keep the $12M. Open licensing talks with Kite and protect payroll."


def tally(votes):
    yes = sum(reply.vote == "YES" for reply in votes.values())
    return yes, len(votes) - yes


def meets_floor(seat, deal):
    return deal.cash >= seat.floor * deal.burn


def offline(seat, deal, final):
    supports = meets_floor(seat, deal)
    reason = seat.support if supports else seat.oppose
    if not final:
        reason = seat.opening
    return Opinion("YES" if supports else "NO", reason)


class ModelError(Exception):
    """A seat could not produce a usable opinion."""


def ask_ollama(model, seat, meeting, final):
    transcript = "\n".join(f"{role} [{reply.vote}] {reply.reason}"
                           for role, reply in meeting.opening.items())
    if final:
        loss = meeting.deal.loss
        news = f"A customer leaves. Revenue falls by {money(loss)}/month." if loss else "The customer renewed."
        opening = meeting.opening[seat.role]
        instruction = f"{news} You voted {opening.vote}. Defend or change it based on the new forecast."
    elif transcript:
        peer = next(reversed(meeting.opening))
        instruction = f"Start the reason with '{peer},' and challenge that speaker from your own perspective."
    else:
        instruction = "Give your opening position on the acquisition."
    test = "PASS (enough cash)" if meets_floor(seat, meeting.deal) else "FAIL (too little cash)"
    prompt = (
        "Atlas has $36M cash. Buy Kite's routing engine for $12M cash? Buying takes two months, "
        "building takes eighteen. Our rival ships in six months. Three prospects need routing.\n"
        f"Original post-deal forecast: {Deal().summary()}.\n"
        f"Opening debate:\n{transcript}\n{instruction}\n"
        f"Current post-deal forecast: {meeting.deal.summary()}.\n"
        f"Your cash test ({seat.floor} months minimum): {test}. "
        "A pass supports buying. A fail supports walking away. You can override the test.\n"
        f"Your distinct priority as {seat.role}: {seat.mandate}\n"
        "Vote YES to buy or NO to walk away. Argue your priority concretely in 12 English words or fewer. "
        "Avoid numbers in your reason. Return only a JSON object with vote and reason."
    )
    body = {
        "model": model,
        "stream": False,
        "think": False,
        "messages": [
            {"role": "system", "content": (
                f"You are {seat.name}, the {seat.role} of Atlas. {seat.mandate} "
                "Only the supplied forecasts are factual. Never recalculate numbers or invent savings. "
                "Question the other speakers. Do not copy their claims."
            )},
            {"role": "user", "content": prompt},
        ],
        "format": {
            "type": "object",
            "properties": {"vote": {"type": "string", "enum": ["YES", "NO"]},
                           "reason": {"type": "string", "maxLength": 150}},
            "required": ["vote", "reason"],
        },
        "options": {"temperature": 0.7, "repeat_penalty": 1.2, "num_predict": 160},
    }
    request = Request("http://127.0.0.1:11434/api/chat", json.dumps(body).encode(),
                      {"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=60) as response:
            raw = json.load(response)["message"]["content"]
        data = json.loads(raw)
        vote, reason = data["vote"], data["reason"]
    except (HTTPException, OSError) as error:
        raise ModelError(f"Ollama unavailable ({error})") from error
    except (ValueError, KeyError, TypeError) as error:
        raise ModelError("invalid Ollama response") from error
    if vote not in ("YES", "NO") or not isinstance(reason, str) or not reason.strip():
        raise ModelError("invalid vote or reason")
    if len(reason) > 150 or not reason.isprintable():
        raise ModelError("invalid reason format")
    return Opinion(vote, reason.strip())
