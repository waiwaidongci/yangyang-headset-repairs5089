"""Use exposure-weighted Poisson regression to predict repair demand."""
import numpy as np
from sklearn.linear_model import PoissonRegressor
from sklearn.preprocessing import StandardScaler

from src.domain.identity import IdentityMap, group_split, holdout_ids
from src.domain.numeric import matrix, number


def evaluate(rows, params, identity: IdentityMap | None = None):
    features = matrix(rows, ["sessions", "mean_age_days", "wet_cleans"])
    counts = matrix(rows, ["repairs"]).ravel()
    hours = matrix(rows, ["loan_hours"]).ravel()
    if counts.sum() == 0:
        raise ValueError("One or more shifts must have observed repairs.")
    if identity is None:
        identity = IdentityMap(row["id"] for row in rows)
    # 同一台物理讲解器（含换号后的班次）整体进入同一折，杜绝串样。
    test = np.array(group_split(rows, identity), dtype=bool)
    if counts[~test].sum() == 0:
        raise ValueError("The training shifts must contain observed repairs.")
    scale = StandardScaler().fit(features[~test])
    data = scale.transform(features)
    model = PoissonRegressor(alpha=params.regularization, max_iter=500)
    model.fit(data[~test], counts[~test] / hours[~test], sample_weight=hours[~test])
    estimate = model.predict(data) * hours
    error = np.abs(counts[test] - estimate[test]).sum() / hours[test].sum()
    cutoff = max(1, float(np.quantile(estimate[test], 0.8)))
    components = identity.components()
    return {
        "metrics": {"rate_error": number(error), "holdout_exposed_hours": number(hours[test].sum())},
        "diagnostics": {"expected_repairs_total": number(estimate[test].sum()), "rate_unit": "repair / loan-hour"},
        "identity": {
            "physical_devices": len(components),
            "grouped_holdout": True,
            "holdout_ids": holdout_ids(rows, test),
            "devices": [{"device": device, "shift_ids": members} for device, members in components.items()
                        if len(members) > 1],
        },
        "records": [
            {"id": rows[i]["id"], "expected_repairs": number(estimate[i]), "observed_repairs": int(counts[i]),
             "loan_hours": number(hours[i]), "review": bool(estimate[i] >= cutoff)}
            for i in np.flatnonzero(test)
        ],
    }
