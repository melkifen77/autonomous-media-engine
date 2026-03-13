from pydantic import BaseModel


class PipelineRunResult(BaseModel):
    signals_collected: int
    products_normalized: int
    clusters_formed: int
    opportunities_scored: int
    status: str = "completed"
