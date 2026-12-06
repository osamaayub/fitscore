"""The structured-output chains retry when a free model returns output that doesn't fit the schema."""

from app.domain.models import ExtractedRequirements
from app.llm import chains


class FlakyStructured:
    """Stands in for llm.with_structured_output: returns None first (bad output), then a real object."""

    def __init__(self):
        self.calls = 0

    def with_structured_output(self, schema):
        def run(_):
            self.calls += 1
            if self.calls == 1:
                return None
            return schema(title="Backend Engineer", requirements=[{"skill": "Python", "importance": "must"}])

        from langchain_core.runnables import RunnableLambda

        return RunnableLambda(run)


def test_extract_retries_after_bad_output():
    llm = FlakyStructured()
    out = chains.extract_chain(llm).invoke({"job": "We need Python."})
    assert isinstance(out, ExtractedRequirements)
    assert llm.calls == 2
