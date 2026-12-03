# Krish's Battlesnake
#
# The game engine calls 4 endpoints on this server:
#   GET  /       -> info()  : what your snake looks like
#   POST /start  -> start() : a game is starting
#   POST /move   -> move()  : pick "up", "down", "left" or "right" (every turn, ~500ms limit)
#   POST /end    -> end()   : the game is over
#
# Strategy in move(), step by step:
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

DIRS = {
    "up": (0, 1),
    "down": (0, -1),
    "left": (-1, 0),
    "right": (1, 0),
}


def info() -> dict:
    print("INFO")
    return {
        "apiversion": "1",
        "author": "Krish Shastri",
        "color": "#084100",    # TODO: pick your colour
        "head": "default",     # TODO: pick a head from your account's customizations
        "tail": "default",     # TODO: pick a tail
    }


def start(game_state: dict):
    print("GAME START")


def end(game_state: dict):
    print("GAME OVER\n")


# ---------- helpers ----------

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
        # A tail moves away next turn, so it's safe UNLESS that snake just ate
        # (when a snake eats, its last two segments are on the same square).
        self.blocked = set()
        for s in self.snakes:
            body = [(p["x"], p["y"]) for p in s["body"]]
            tail_moves = len(body) > 1 and body[-1] != body[-2]
            for p in (body[:-1] if tail_moves else body):
                self.blocked.add(p)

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

def move(game_state: dict) -> dict:
    board = Board(game_state)
    me = board.me
    head = (me["head"]["x"], me["head"]["y"])
    my_len = me["length"]
    health = me["health"]
    turn = game_state["turn"]

    others = [s for s in board.snakes if s["id"] != me["id"]]
    longest_other = max((s["length"] for s in others), default=0)

    # Squares enemy heads could move into next turn, with that enemy's length.
    enemy_next = {}
    for s in others:
        eh = (s["head"]["x"], s["head"]["y"])
        for n in board.neighbours(eh):
            enemy_next[n] = max(enemy_next.get(n, 0), s["length"])

    # "Danger" squares: where a snake as long or longer than me could put its head.
    # Moving there risks a head-to-head I'd lose.
    danger = {p for p, ln in enemy_next.items() if ln >= my_len}
    enemy_starts = list(enemy_next.keys())

    hungry = health < 40 or my_len <= longest_other + 1
    my_tail = (me["body"][-1]["x"], me["body"][-1]["y"])

    scores = {}
    for d in DIRS:
        nxt = board.step(head, d)

        # Rules 1 & 2: hard no.
        if not board.free(nxt):
            continue

        score = 0.0

        # Rule 3: head-to-head.
        if nxt in enemy_next:
            if enemy_next[nxt] >= my_len:
                score -= 500        # we'd lose (or tie = both die)
            else:
                score += 30         # we'd win, go hunting

        # Rule 4: room to breathe.
        space = board.flood_fill(nxt, limit=my_len * 2 + 5)
        if space < my_len:
            score -= 1000 + (my_len - space) * 10   # trap
        else:
            score += min(space, my_len * 2) * 2

        # Rule 4 (careful version): same count, but pretend the danger squares are
        # walls. Catches moves where an enemy can slam the door on me next turn.
        if others:
            safe_space = board.flood_fill(nxt, limit=my_len * 2 + 5, avoid=danger - {nxt})
            if safe_space < my_len:
                score -= 300

        # Rule 4a: one turn ahead. After this move, how many exits will I have?
        exits = [n for n in board.neighbours(nxt) if board.free(n) and n not in danger]
        if not exits:
            score -= 400
        elif len(exits) == 1:
            score -= 40

        # Rule 4c: territory. Prefer moves that give me more of the board than my enemies.
        if others:
            score += board.territory(nxt, enemy_starts) * 1.5

        # Rule 4d: walls are where snakes get pinned. Stay off them when enemies are around.
        if others and not board.wrapped:
            if nxt[0] in (0, board.w - 1) or nxt[1] in (0, board.h - 1):
                score -= 8

        # Rule 4b: can I still reach my own tail? If yes, I can never be trapped,
        # because I can just follow it around in a loop.
        if board.can_reach(nxt, my_tail):
            score += 60

        # Rule 5: food. Only chase it when it helps; extra length just fills the board.
        dist = board.food_distance(nxt)
        if hungry and dist is not None:
            score += 100 / (dist + 1)
        if nxt in board.food:
            if health < 20:
                score += 200
            elif not hungry:
                score -= 20

        # Rule 6: hazards cost health.
        if nxt in board.hazards:
            score -= 50 if health > 50 else 150

        scores[d] = score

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