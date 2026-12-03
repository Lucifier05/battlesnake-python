"""Tests for the Battlesnake brain.

Each test builds a small, hand-made board and checks one rule.
Coordinates are (x, y) with (0, 0) at the bottom left, like the real game.
"""

import main
from main import Board, move, read_situation, score_move


def snake(id, body, health=100):
    """Build a snake in the game's JSON shape. body[0] is the head."""
    return {
        "id": id,
        "health": health,
        "body": [{"x": x, "y": y} for x, y in body],
        "head": {"x": body[0][0], "y": body[0][1]},
        "length": len(body),
    }


def game(me, others=(), width=11, height=11, food=(), hazards=(), ruleset="standard"):
    """Build a full game_state like the one the engine sends to /move."""
    return {
        "game": {"ruleset": {"name": ruleset}},
        "turn": 10,
        "board": {
            "width": width,
            "height": height,
            "food": [{"x": x, "y": y} for x, y in food],
            "hazards": [{"x": x, "y": y} for x, y in hazards],
            "snakes": [me, *others],
        },
        "you": me,
    }


# ---------- Board helpers ----------

def test_tail_is_free_because_it_moves_away():
    me = snake("me", [(5, 5), (5, 4), (5, 3)])
    board = Board(game(me))
    assert board.free((5, 3))
    assert not board.free((5, 4))


def test_tail_is_blocked_right_after_eating():
    # After eating, the last two segments sit on the same square.
    me = snake("me", [(5, 5), (5, 4), (5, 4)])
    board = Board(game(me))
    assert not board.free((5, 4))


def test_enemy_tail_is_blocked_if_enemy_can_eat():
    me = snake("me", [(0, 0), (0, 1), (0, 2)])
    enemy = snake("enemy", [(5, 5), (5, 4), (5, 3)])
    board = Board(game(me, [enemy], food=[(5, 6)]))
    assert not board.free((5, 3))


def test_wrapped_board_wraps_around_the_edge():
    me = snake("me", [(0, 0), (1, 0), (2, 0)])
    board = Board(game(me, ruleset="wrapped"))
    assert board.step((0, 0), "left") == (10, 0)
    assert board.step((0, 0), "down") == (0, 10)


def test_flood_fill_counts_reachable_squares():
    # 3x3 board, my one-square body in the middle: 8 squares are reachable from a corner.
    me = snake("me", [(1, 1)])
    board = Board(game(me, width=3, height=3))
    assert board.flood_fill((0, 0), limit=100) == 8


def test_territory_counts_squares_i_reach_first():
    # 5x2 board. I start at the left end, the enemy at the right end.
    # Squares the same distance from both are ties and don't count for me.
    me = snake("me", [(0, 1)])
    enemy = snake("enemy", [(4, 1)])
    board = Board(game(me, [enemy], width=5, height=2))
    assert board.territory((0, 0), [(4, 0)]) == 3


def test_food_distance_is_shortest_path():
    me = snake("me", [(0, 0), (0, 1), (0, 2)])
    board = Board(game(me, food=[(4, 0)]))
    assert board.food_distance((1, 0)) == 3


# ---------- Decisions ----------

def test_never_moves_off_the_board_or_into_itself():
    # Head in the bottom-left corner, body going up: the only legal move is right.
    me = snake("me", [(0, 0), (0, 1), (0, 2)])
    assert move(game(me))["move"] == "right"


def test_avoids_head_to_head_with_a_longer_snake():
    me = snake("me", [(5, 5), (5, 4), (5, 3)])
    enemy = snake("enemy", [(7, 5), (8, 5), (9, 5), (10, 5)])  # can move its head to (6, 5)
    for _ in range(20):  # ties are broken randomly, so check many times
        assert move(game(me, [enemy]))["move"] != "right"


def test_avoids_a_dead_end_pocket():
    # An enemy body walls off a 3-square pocket at the bottom left.
    # Going left leads into it; my body is 5 long, so that's a trap. Going up is open.
    me = snake("me", [(3, 0), (4, 0), (5, 0), (6, 0), (7, 0)])
    wall = snake("enemy", [(0, 3), (0, 2), (0, 1), (1, 1), (2, 1), (2, 2), (2, 3), (2, 4)])
    board = Board(game(me, [wall]))
    sit = read_situation(board)
    assert score_move(board, sit, (2, 0)) < score_move(board, sit, (3, 1))
    assert move(game(me, [wall]))["move"] == "up"


def test_eats_adjacent_food_when_starving():
    me = snake("me", [(5, 5), (5, 4), (5, 3)], health=10)
    assert move(game(me, food=[(4, 5)]))["move"] == "left"


def test_returns_a_move_even_when_every_move_is_fatal():
    # 2x2 board completely filled: no safe move, but it must still answer.
    me = snake("me", [(0, 0), (1, 0), (1, 1), (0, 1), (0, 1)])
    assert move(game(me, width=2, height=2))["move"] in main.DIRS


def test_info_has_required_fields():
    data = main.info()
    assert data["apiversion"] == "1"
    assert {"author", "color", "head", "tail"} <= data.keys()
