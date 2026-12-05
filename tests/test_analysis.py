import pytest
from scripts.generate_data import generate
from src.analysis import bootstrap_difference, compute, validate


def test_generated_data_valid():
    df=generate(n_per_arm=100, seed=42)
    assert len(df)==200
    assert validate(df) is df


def test_duplicate_user_id_is_detected():
    df=generate(n_per_arm=100, seed=42)
    df.loc[1, "user_id"] = df.loc[0, "user_id"]
    with pytest.raises(ValueError, match="Duplicates"):
        validate(df)


def test_no_revenue_on_nonpurchase():
    df=generate(n_per_arm=100, seed=42)
    index=df.index[df.converted.eq(0)][0]
    df.loc[index, "order_value_rub"]=900
    with pytest.raises(ValueError, match="Non-buyer"):
        validate(df)


def test_mean_difference_ci_has_two_numeric_bounds():
    ci=bootstrap_difference([0, 1, 2], [5, 6, 7], n_boot=200)
    assert ci[0] < ci[1]


def test_summary_matches_counts():
    df=generate(n_per_arm=300, seed=123)
    r=compute(df)
    assert r["n_control"] + r["n_treatment"] == 600
    assert r["n_control"] > 200
    assert r["n_treatment"] > 200
    assert r["conversions_control"] == df.loc[df.variant.eq("control"),"converted"].sum()


def test_infinite_order_value_is_rejected():
    df = generate(n_per_arm=100, seed=42)
    df["order_value_rub"] = df.order_value_rub.astype(float)
    df.loc[df.index[df.converted.eq(1)][0], "order_value_rub"] = float("inf")
    with pytest.raises(ValueError, match="finite"):
        validate(df)


def test_report_flags_bad_assignment_instead_of_claiming_uplift(tmp_path, monkeypatch):
    from src import analysis

    df = generate(n_per_arm=300, seed=123)
    imbalanced = df.loc[df.variant.eq("control")].head(100)
    imbalanced = df.loc[df.variant.eq("treatment") | df.user_id.isin(imbalanced.user_id)]
    metrics = compute(imbalanced)
    assert metrics["srm_p_value"] < 0.001
    assert metrics["recommendation"] == "Do not roll out based on this experiment alone"

    monkeypatch.setattr(analysis, "ROOT", tmp_path)
    (tmp_path / "reports").mkdir()
    analysis.report(metrics)
    text = (tmp_path / "reports" / "findings.md").read_text(encoding="utf-8")
    assert "SRM alarm at p" in text
    assert "assignment imbalance blocks a rollout conclusion" in text
    assert "No SRM alarm" not in text
