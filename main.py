# Krish's Battlesnake
#
# The game engine calls 4 endpoints on this server:
#   GET  /       -> info()  : what your snake looks like
#   POST /start  -> start() : a game is starting
#   POST /move   -> move()  : pick "up", "down", "left" or "right" (every turn, ~500ms limit)
#   POST /end    -> end()   : the game is over
#
# Strategy: every turn, score each of the 4 moves and pick the best one.
#   1. Never leave the board (unless the map is "wrapped").
#   2. Never run into any snake's body (yours or others').
#   3. Avoid head-to-head fights with snakes that are as long or longer than you;
#      go for them if you're longer (you win those).
#   4. Flood fill: don't enter a pocket smaller than your body (that's a slow death).
#   5. Go for food when hungry or when you're not the biggest snake.
#   6. Avoid hazard squares (Royale maps) when there is another option.
#   7. Look one turn ahead: avoid squares that leave no exit, or that an enemy can wall off.
#   8. Territory: prefer moves that give me more of the board than enemies (Voronoi).

import random
from collections import deque
from dataclasses import dataclass

DIRS = {
    "up": (0, 1),
    "down": (0, -1),
    "left": (-1, 0),
    "right": (1, 0),
}

# ---------- scoring weights ----------
# Every rule adds or subtracts points. Tune these after reading the logs from lost games.

LOSING_HEAD_TO_HEAD = -500      # an equal or longer enemy could move into the same square
WINNING_HEAD_TO_HEAD = 30       # a shorter enemy could move there; I'd win that fight
TRAP = -1000                    # the move leads into a pocket smaller than my body
TRAP_PER_MISSING_SQUARE = -10   # ...and the smaller the pocket, the worse
SPACE_PER_SQUARE = 2            # reward for open space (capped at 2x my length)
DOOR_CLOSED = -300              # an enemy can cut me off next turn
NO_EXIT = -400                  # after this move, I'd have no safe next move
ONE_EXIT = -40                  # ...or only one
TERRITORY_PER_SQUARE = 1.5      # squares I can reach before any enemy
WALL = -8                       # snakes get pinned against walls
TAIL_REACHABLE = 60             # I can follow my own tail, so I can't be trapped
FOOD_PULL = 100                 # pull towards the nearest food when hungry (divided by distance)
STARVING_FOOD = 200             # eat now if health is critical
UNNEEDED_FOOD = -20             # extra length just fills up the board
HAZARD = -50                    # hazards cost health...
HAZARD_LOW_HEALTH = -150        # ...which matters more when health is already low

HUNGRY_BELOW = 40               # health below this = go find food
STARVING_BELOW = 20             # health below this = eat if food is right there


def info() -> dict:
    print("INFO")
    return {
        "apiversion": "1",
        "author": "Krish Shastri",
        "color": "#084100",
        "head": "default",
        "tail": "default",
    }


def start(game_state: dict):
    print("GAME START")


def end(game_state: dict):
    print("GAME OVER\n")


# ---------- board helpers ----------

class Board:
    def __init__(self, game_state: dict):
        b = game_state["board"]
        self.w = b["width"]
        self.h = b["height"]
        self.me = game_state["you"]
        self.snakes = b["snakes"]
        self.food = {(f["x"], f["y"]) for f in b["food"]}
        self.hazards = {(z["x"], z["y"]) for z in b.get("hazards", [])}
        self.wrapped = game_state["game"]["ruleset"]["name"] == "wrapped"

        # Squares that will be blocked next turn.
        # A tail moves away next turn, so it's usually safe. Two exceptions:
        #   - the snake just ate (its last two segments are on the same square), or
        #   - it's an enemy whose head is next to food: it might eat this turn,
        #     and then its tail stays where it is.
        self.blocked = set()
        for s in self.snakes:
            body = [(p["x"], p["y"]) for p in s["body"]]
            tail_moves = len(body) > 1 and body[-1] != body[-2]
            if s["id"] != self.me["id"] and self._could_eat(body[0]):
                tail_moves = False
            for p in (body[:-1] if tail_moves else body):
                self.blocked.add(p)

    def _could_eat(self, head):
        return any(n in self.food for n in self.neighbours(head))

    def step(self, pos, d):
        dx, dy = DIRS[d]
        x, y = pos[0] + dx, pos[1] + dy
        if self.wrapped:
            return (x % self.w, y % self.h)
        return (x, y)

    def in_bounds(self, p):
        return 0 <= p[0] < self.w and 0 <= p[1] < self.h

    def free(self, p):
        return self.in_bounds(p) and p not in self.blocked

    def neighbours(self, p):
        return [self.step(p, d) for d in DIRS]

    def flood_fill(self, start, limit, avoid=frozenset()):
        """How many squares can I reach from `start`? Stops counting at `limit`.
        `avoid` = extra squares to treat as walls (e.g. where enemies might move)."""
        seen = {start}
        q = deque([start])
        while q and len(seen) < limit:
            cur = q.popleft()
            for n in self.neighbours(cur):
                if n not in seen and self.free(n) and n not in avoid:
                    seen.add(n)
                    q.append(n)
        return len(seen)

    def can_reach(self, start, target):
        """Is there a free path from `start` to `target`? (target may be blocked, e.g. a tail)"""
        if start == target:
            return True
        seen = {start}
        q = deque([start])
        while q:
            cur = q.popleft()
            for n in self.neighbours(cur):
                if n == target:
                    return True
                if n not in seen and self.free(n):
                    seen.add(n)
                    q.append(n)
        return False

    def territory(self, my_start, enemy_starts):
        """Voronoi: how many squares can I reach BEFORE any enemy can?
        More territory = more room to live, and less chance of getting cut off."""
        owner = {}
        dist = {}
        q = deque()
        for p in enemy_starts:
            if p not in dist and self.free(p):
                dist[p] = 0
                owner[p] = "enemy"
                q.append(p)
        if my_start in dist:
            owner[my_start] = "tie"
        else:
            dist[my_start] = 0
            owner[my_start] = "me"
            q.append(my_start)
        while q:
            cur = q.popleft()
            for n in self.neighbours(cur):
                if not self.free(n):
                    continue
                if n not in dist:
                    dist[n] = dist[cur] + 1
                    owner[n] = owner[cur]
                    q.append(n)
                elif dist[n] == dist[cur] + 1 and owner[n] != owner[cur]:
                    owner[n] = "tie"
        return sum(1 for o in owner.values() if o == "me")

    def food_distance(self, start):
        """BFS distance from `start` to the nearest food (None if unreachable)."""
        if not self.food:
            return None
        seen = {start}
        q = deque([(start, 0)])
        while q:
            cur, dist = q.popleft()
            if cur in self.food:
                return dist
            for n in self.neighbours(cur):
                if n not in seen and self.free(n):
                    seen.add(n)
                    q.append((n, dist + 1))
        return None


# ---------- the brain ----------

@dataclass
class Situation:
    """Everything about this turn that doesn't depend on which move I pick."""
    head: tuple
    tail: tuple
    length: int
    health: int
    hungry: bool
    has_enemies: bool
    enemy_next: dict     # square -> length of the longest enemy that could move its head there
    danger: set          # squares where an equal or longer enemy could move its head
    enemy_starts: list   # every square an enemy head could reach next turn


def read_situation(board: Board) -> Situation:
    me = board.me
    length = me["length"]
    others = [s for s in board.snakes if s["id"] != me["id"]]
    longest_other = max((s["length"] for s in others), default=0)

    enemy_next = {}
    for s in others:
        eh = (s["head"]["x"], s["head"]["y"])
        for n in board.neighbours(eh):
            enemy_next[n] = max(enemy_next.get(n, 0), s["length"])

    return Situation(
        head=(me["head"]["x"], me["head"]["y"]),
        tail=(me["body"][-1]["x"], me["body"][-1]["y"]),
        length=length,
        health=me["health"],
        hungry=me["health"] < HUNGRY_BELOW or length <= longest_other + 1,
        has_enemies=bool(others),
        enemy_next=enemy_next,
        danger={p for p, ln in enemy_next.items() if ln >= length},
        enemy_starts=list(enemy_next.keys()),
    )


def score_move(board: Board, sit: Situation, nxt: tuple):
    """Score one possible next square. Returns None if the move is instant death."""

    # Rules 1 & 2: off the board or into a body = hard no.
    if not board.free(nxt):
        return None

    score = 0.0

    # Rule 3: head-to-head.
    if nxt in sit.enemy_next:
        score += LOSING_HEAD_TO_HEAD if sit.enemy_next[nxt] >= sit.length else WINNING_HEAD_TO_HEAD

    # Rule 4: room to breathe. If I eat on this move I grow by one,
    # so I need one more square of room.
    needed = sit.length + 1 if nxt in board.food else sit.length
    space = board.flood_fill(nxt, limit=needed * 2 + 5)
    if space < needed:
        score += TRAP + (needed - space) * TRAP_PER_MISSING_SQUARE
    else:
        score += min(space, needed * 2) * SPACE_PER_SQUARE

    # Rule 4 (careful version): same count, but pretend the danger squares are walls.
    # Catches moves where an enemy can slam the door on me next turn.
    if sit.has_enemies:
        safe_space = board.flood_fill(nxt, limit=needed * 2 + 5, avoid=sit.danger - {nxt})
        if safe_space < needed:
            score += DOOR_CLOSED

    # Rule 7: one turn ahead. After this move, how many exits will I have?
    exits = [n for n in board.neighbours(nxt) if board.free(n) and n not in sit.danger]
    if not exits:
        score += NO_EXIT
    elif len(exits) == 1:
        score += ONE_EXIT

    # Rule 8: territory. Prefer moves that give me more of the board than my enemies.
    if sit.has_enemies:
        score += board.territory(nxt, sit.enemy_starts) * TERRITORY_PER_SQUARE

    # Walls are where snakes get pinned. Stay off them when enemies are around.
    if sit.has_enemies and not board.wrapped:
        if nxt[0] in (0, board.w - 1) or nxt[1] in (0, board.h - 1):
            score += WALL

    # Can I still reach my own tail? If yes, I can never be trapped,
    # because I can just follow it around in a loop.
    if board.can_reach(nxt, sit.tail):
        score += TAIL_REACHABLE

    # Rule 5: food. Only chase it when it helps; extra length just fills the board.
    dist = board.food_distance(nxt)
    if sit.hungry and dist is not None:
        score += FOOD_PULL / (dist + 1)
    if nxt in board.food:
        if sit.health < STARVING_BELOW:
            score += STARVING_FOOD
        elif not sit.hungry:
            score += UNNEEDED_FOOD

    # Rule 6: hazards cost health.
    if nxt in board.hazards:
        score += HAZARD if sit.health > 50 else HAZARD_LOW_HEALTH

    return score


def move(game_state: dict) -> dict:
    board = Board(game_state)
    sit = read_situation(board)
    turn = game_state["turn"]

    scores = {}
    for d in DIRS:
        s = score_move(board, sit, board.step(sit.head, d))
        if s is not None:
            scores[d] = s

    if not scores:
        # Every move is fatal. Pick anything.
        choice = random.choice(list(DIRS))
        print(f"TURN {turn}: no safe moves, going {choice}")
        return {"move": choice}

    best = max(scores.values())
    choice = random.choice([d for d, s in scores.items() if s == best])
    print(f"TURN {turn}: {choice}  scores={ {k: round(v) for k, v in scores.items()} }")
    return {"move": choice}


if __name__ == "__main__":
    from server import run_server

    run_server({"info": info, "start": start, "move": move, "end": end})
