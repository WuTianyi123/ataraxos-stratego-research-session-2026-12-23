"""Study agents for the local Stratego/Ataraxos evaluation (LLM-authored, no RL weights)."""

from .heuristic import (  # noqa: F401
    HeuristicAgent,
    PublicState,
    combat_outcome,
    attack_ev,
    decode_action,
    encode_action,
    state_from_public_planes,
    estimate_generic_belief,
    filter_openbook_candidates,
    score_legal_actions,
    load_arrangement_strings,
    arrangement_strings_to_matrix,
)

__all__ = ["HeuristicAgent"]
