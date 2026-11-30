from enum import StrEnum


class Role(StrEnum):
    ANALYST = "analyst"
    REVIEWER = "reviewer"
    READER = "reader"
    KEEPER = "keeper"


class RunState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Verdict(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


class GovernanceState(StrEnum):
    # 最新更正下可签收的版本
    CURRENT = "current"
    # 有更正入账后暂停，等待重训重算
    HELD = "held"
    # 已签收运行在后续更正后冻结保留，库房仍按原预测交班
    SUPERSEDED = "superseded"
