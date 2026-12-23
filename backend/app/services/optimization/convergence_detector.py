class ConvergenceDetector:
    """Stop once a round produced nothing that beats the champion (the first round gets a second try)."""

    def has_converged(self, iteration: int, champion_changed: bool) -> bool:
        return iteration > 0 and not champion_changed
