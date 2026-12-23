"""Questions that once got a confident answer to something else."""

import pytest
from app.schemas.requests import ResourceIn
from app.services import ingest
from app.services.copilot import intent

FLEET = ["Engine East", "Crew North"]


@pytest.mark.parametrize(
    "q,kind",
    [
        ("There is a fire in my building help", "emergency"),
        ("I see smoke near my house, what do I do?", "emergency"),
        ("What burned on my farm yesterday?", "emergency"),
        ("Should we evacuate?", "emergency"),
        ("How much burned in my latest simulation?", "simulation"),
        ("Did fire spread faster in my experiment?", "compare"),
        ("Why did Engine East go to that zone?", "allocation"),
        ("What did Crew North do?", "allocation"),
        ("Did a faster dispatch help in my experiment?", "compare"),
        ("How accurate is Blazewatch?", "blazewatch"),
        ("How accurate is the model?", "accuracy"),
        ("How many recorded fires are there?", "records"),
        ("What was the largest fire?", "records"),
        ("What are the highest-risk places?", "risk"),
        ("What data do you use?", "data"),
        ("Explain the current simulation", "simulation"),
        ("Is the drone data reliable?", "blazewatch"),
        ("What limits this prediction?", "limits"),
        ("Who won the election?", "help"),
        ("What is the capital of France?", "help"),
    ],
)
def test_question_reaches_the_right_records(q, kind):
    assert intent(q, FLEET) == kind


def ask(client, q):
    r = client.post("/api/v1/copilot/ask", json={"question": q})
    assert r.status_code == 200
    return r.json()["messages"][-1]["content"]


def test_emergency_gets_help_and_no_figures(client_for):
    a = ask(client_for("emergency"), "My house is on fire")
    assert "112" in a and "911" in a and "burned" not in a


def test_blazewatch_answers_the_question_asked(client_for):
    c = client_for("precise")
    assert "Speed" in ask(c, "What is the wind in Fire 2?")
    one = ask(c, "How big is Fire 1 at 5 hours?")
    assert "| 5 h |" in one and "| 11 h |" not in one
    assert "three fires" in ask(c, "How fast is Fire 3 spreading?")
    assert "optimistic" in ask(c, "How accurate is Blazewatch?")


def test_resource_speed_has_a_floor():
    with pytest.raises(ValueError):
        ResourceIn(name="Slow", kind="crew", row=1, col=1, speed=1e-12)


def test_semicolon_csv_with_decimal_commas(tmp_path):
    f = tmp_path / "eu.csv"
    f.write_text("latitude;longitude;date\n10,5;76,25;2020-01-01\n")
    row = ingest.read_table(f, "CSV").iloc[0]
    assert (row.latitude, row.longitude) == (10.5, 76.25)
