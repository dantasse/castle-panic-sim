from castle_panic import strategy


@strategy
def my_idea(state, moves):
    """Catch the closest monster, but prefer my own cards over asking for help."""
    catches = [m for m in moves if m.kind == "catch"]
    if catches:
        return max(catches, key=lambda m: (m.pos, m.player == state.current, -m.card.reach))
    return moves[0]
