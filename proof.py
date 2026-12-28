"""Offline proof: real EvaluatorOptimizerLLM (mcp-agent 0.2.6) driven by deterministic fakes.
No API key, no network. Fakes are test doubles for the LLM boundary only."""
import asyncio
from mcp_agent.workflows.llm.augmented_llm import AugmentedLLM
from mcp_agent.workflows.evaluator_optimizer.evaluator_optimizer import (
    EvaluatorOptimizerLLM, EvaluationResult, QualityRating)

class FakeOptimizer(AugmentedLLM):
    def __init__(self, drafts):
        super().__init__(name="fake-optimizer")
        self.drafts = list(drafts); self.calls = 0
    async def generate(self, message, request_params=None):
        draft = self.drafts[min(self.calls, len(self.drafts)-1)]; self.calls += 1
        return [draft]
    async def generate_structured(self, message, response_model, request_params=None):
        raise NotImplementedError
    async def generate_str(self, message, request_params=None):
        return (await self.generate(message, request_params))[0]
    def message_str(self, message): return str(message)
    def message_param_str(self, message): return str(message)

class FakeEvaluator(AugmentedLLM):
    def __init__(self, ratings, needs_improvement=True):
        super().__init__(name="fake-evaluator")
        self.ratings = list(ratings); self.calls = 0; self.ni = needs_improvement
    async def generate(self, message, request_params=None): return ["eval"]
    async def generate_structured(self, message, response_model, request_params=None):
        rating = self.ratings[min(self.calls, len(self.ratings)-1)]; self.calls += 1
        return EvaluationResult(rating=rating, feedback=f"rating={rating.name}",
                                needs_improvement=self.ni, focus_areas=["fix it"])
    async def generate_str(self, message, request_params=None):
        return (await self.generate(message, request_params))[0]
    def message_str(self, message): return str(message)
    def message_param_str(self, message): return str(message)

def approved(loop):
    """Hard gate the article teaches: ship only if last rating met min_rating."""
    if not loop.refinement_history: return False
    last = loop.refinement_history[-1]["evaluation_result"]
    return last.rating.value >= loop.min_rating.value

async def run(drafts, ratings, max_refinements=3, ni=True):
    loop = EvaluatorOptimizerLLM(
        optimizer=FakeOptimizer(drafts), evaluator=FakeEvaluator(ratings, ni),
        min_rating=QualityRating.GOOD, max_refinements=max_refinements)
    result = await loop.generate("write the thing")
    return loop, result

async def main():
    # 1 happy path: approves first try
    loop, result = await run(["draft-1"], [QualityRating.EXCELLENT])
    assert result == ["draft-1"] and len(loop.refinement_history) == 1 and approved(loop)
    print("case1 happy: result=draft-1 history=1 approved=True PASS")
    # 2 exhaustion: never passes, loop still returns a draft silently
    loop, result = await run(["d1","d2","d3","d4"], [QualityRating.FAIR]*9, max_refinements=3)
    ratings = [h["evaluation_result"].rating.name for h in loop.refinement_history]
    assert len(loop.refinement_history) == 3, ratings
    assert result == ["d1"] and not approved(loop)
    print(f"case2 exhaustion: returned={result} history={len(loop.refinement_history)} ratings={ratings} approved=False PASS")
    # 3 low rating + needs_improvement=False exits early as 'acceptable'
    loop, result = await run(["weak-draft"], [QualityRating.POOR], ni=False)
    assert len(loop.refinement_history) == 1 and not approved(loop)
    print("case3 poor-but-no-improvement: exits attempt=1, gate blocks PASS")
    # 4 best_response: FAIR then POOR -> returns the FAIR draft, not the last
    loop, result = await run(["fair-draft","poor-draft","x"], [QualityRating.FAIR, QualityRating.POOR, QualityRating.POOR])
    assert result == ["fair-draft"] and len(loop.refinement_history) == 3 and not approved(loop)
    print(f"case4 best-tracking: returned={result} history={len(loop.refinement_history)} PASS")
    # 5 replay determinism
    a,_ = await run(["d1","d2"], [QualityRating.FAIR, QualityRating.GOOD])
    b,_ = await run(["d1","d2"], [QualityRating.FAIR, QualityRating.GOOD])
    ha=[h["evaluation_result"].rating.name for h in a.refinement_history]
    hb=[h["evaluation_result"].rating.name for h in b.refinement_history]
    assert ha==hb==["FAIR","GOOD"]
    print(f"case5 replay: {ha} == {hb} PASS")
    # 6 acceptance truth table: rating x needs_improvement (min_rating=GOOD)
    rows=[]
    for rating in [QualityRating.POOR, QualityRating.FAIR, QualityRating.GOOD, QualityRating.EXCELLENT]:
        for ni in [True, False]:
            loop, result = await run(["d1","d2","d3","d4"], [rating]*9, max_refinements=3, ni=ni)
            exits_early = len(loop.refinement_history) == 1
            expected_early = rating.value >= QualityRating.GOOD.value or not ni
            assert exits_early == expected_early, (rating, ni, len(loop.refinement_history))
            assert approved(loop) == (rating.value >= QualityRating.GOOD.value), (rating, ni)
            rows.append(f"{rating.name}/ni={ni}:history={len(loop.refinement_history)},gate={approved(loop)}")
    print("case6 truth-table: " + " ".join(rows) + " PASS")
    print("ALL PASS")

asyncio.run(main())
