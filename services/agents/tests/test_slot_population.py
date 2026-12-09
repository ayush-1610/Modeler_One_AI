"""The Population slot agent (T41; T16 part 4): the subjects' demographics (species, population database, ethnicity,
sex split, mean age, weight, height, number of subjects) as T14's candidates (value, unit, quote, file, reason), the
slots the catalog's (0.5, harvested from the OSP golden files: OriginData and a Population's Settings). A value the
files do not state stays empty. Scripted answers; no paid model is called; the delivery is synthetic."""

from __future__ import annotations

import json
from typing import Any

import pytest

from modeler_agents.dataroom.stages import _used_files
from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.slots import population as pop
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.reading import read_uploads
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace
from pbpk_domain import slots as slot_catalog

pytestmark = pytest.mark.req("T-47")

SUBJECTS = "Twelve healthy subjects (8 men and 4 women), Japanese, were enrolled; n = 12."
AGE = "Mean age was 32.5 years (range 19–45); mean body weight 68.2 ± 9.1 kg."
PROTOCOL = f"# Subjects\n\n{SUBJECTS}\n\n{AGE}\n"
MALES = "# Subjects\n\n24 healthy male volunteers took part.\n"


class Scripted:
    provider, model = "scripted", "v1"

    def __init__(self, answers: list[dict[str, Any]]):
        self.answers = list(answers)
        self.seen: list[str] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        last = messages[-1]
        if last["role"] == "tool":
            self.seen.append(last["content"])
            if last["content"] == "saved" or not self.answers:
                return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        answer = self.answers.pop(0)
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{len(self.seen)}", name="submit_population",
                                                           arguments=answer, raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


def _store(tmp_path, name: str, text: str) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload(name, text.encode(), by="user:m")
    read_uploads(store, use_ocr=False)
    return store


def _pool(tmp_path, text: str = PROTOCOL):
    return _used_files(_store(tmp_path, "p.md", text))


def _a(slot_id: str, value: Any, quote: str, unit: str = "", reason: str = "stated") -> dict[str, Any]:
    return {"slot_id": slot_id, "value": value, "unit": unit, "file": "p.md", "quote": quote, "reason": reason}


SEX = _a(pop.FEMALES, 33.3, SUBJECTS, "%", "4 of 12 are women")
MEAN_AGE = _a(pop.AGE, 32.5, AGE, "years")
WEIGHT = _a(pop.WEIGHT, 68.2, AGE, "kg")
FULL = {"slots": [_a(pop.SPECIES, "Human", SUBJECTS), _a(pop.POPULATION, "Japanese_Population", SUBJECTS),
                  _a(pop.ETHNICITY, "Japanese", SUBJECTS), SEX, MEAN_AGE, WEIGHT,
                  _a(pop.HEIGHT, None, "", reason="the files give no height"), _a(pop.SUBJECTS, 12, SUBJECTS)]}


def _by(got) -> dict[str, list]:
    out: dict[str, list] = {}
    for c in got:
        out.setdefault(c.slot_id, []).append(c)
    return out


def test_population_slots_are_the_catalogs_harvested_individual_slots():
    ids = [s.id for s in pop.population_slots()]
    assert ids == [pop.SPECIES, pop.POPULATION, pop.ETHNICITY, pop.FEMALES, pop.AGE, pop.WEIGHT, pop.HEIGHT,
                   pop.SUBJECTS]
    assert slot_catalog.catalog().version == "0.5"
    assert "OriginData Age in year(s)" in slot_catalog.get(pop.AGE).names_from
    assert "ProportionOfFemales" in slot_catalog.get(pop.FEMALES).names_from


def test_demographics_with_their_quotes_and_an_unstated_value_stays_empty(tmp_path):
    # Done when (T41): a mean age, a weight with its unit and a sex split, each with its quote on a harvested slot; a
    # value the files do not state (height) stays empty, saying why.
    store = _store(tmp_path, "p.md", PROTOCOL)
    model = Scripted([FULL])
    got = _by(pop.run_population(store, model, actor="user:m"))
    assert model.seen == ["saved"]
    (age,) = got[pop.AGE]
    assert (age.value, age.unit, age.quote, age.file) == (32.5, "years", AGE, "p.md")
    (weight,) = got[pop.WEIGHT]
    assert (weight.value, weight.unit, weight.quote) == (68.2, "kg", AGE)
    (sex,) = got[pop.FEMALES]
    assert (sex.value, sex.unit, sex.quote) == (33.3, "%", SUBJECTS)
    assert "100 × 4 / 12 = 33.3 %" in sex.reason
    (height,) = got[pop.HEIGHT]
    assert height.value is None and "no height" in height.reason
    assert got[pop.SPECIES][0].value == "Human" and got[pop.SUBJECTS][0].value == 12.0
    assert got[pop.POPULATION][0].value == "Japanese_Population" and "a person confirms" in got[pop.POPULATION][0].reason
    assert got[pop.ETHNICITY][0].value == "Japanese"
    stored = store.slot_candidates("individual")
    assert stored["agent"]["prompt"] == pop.PROMPT_VERSION and len(stored["candidates"]) == 8


def test_men_only_is_no_females_and_a_wrong_share_is_refused(tmp_path):
    pool = _pool(tmp_path, MALES)
    quote = "24 healthy male volunteers took part."
    got, problems = pop.candidates(pop.PopulationAnswer(slots=[_a(pop.FEMALES, 0, quote, "%")]), pool)
    assert not problems and _by(got)[pop.FEMALES][0].value == 0.0
    got, problems = pop.candidates(pop.PopulationAnswer(slots=[_a(pop.FEMALES, 50, quote, "%")]), pool)
    assert problems == [f"{pop.FEMALES}: the quote states 0 % females (0 women of 24 subjects: 100 × 0 / 24 = 0 %), not 50"]
    assert _by(got)[pop.FEMALES][0].value is None


def test_a_percentage_beside_male_gives_the_females_share(tmp_path):
    text = "# Subjects\n\nOf the 40 subjects, 58% were male.\n"
    pool = _pool(tmp_path, text)
    got, problems = pop.candidates(pop.PopulationAnswer(slots=[_a(pop.FEMALES, 42, "Of the 40 subjects, 58% were male.",
                                                                   "%")]), pool)
    assert not problems and _by(got)[pop.FEMALES][0].value == 42.0


def test_a_range_bound_or_a_standard_deviation_is_not_a_mean(tmp_path):
    pool = _pool(tmp_path)
    answer = pop.PopulationAnswer(slots=[_a(pop.AGE, 19, AGE, "years"), _a(pop.WEIGHT, 9.1, AGE, "kg")])
    got, problems = pop.candidates(answer, pool)
    assert len(problems) == 2 and all("range's bound or a standard deviation" in p for p in problems)
    assert _by(got)[pop.AGE][0].value is None and _by(got)[pop.WEIGHT][0].value is None


def test_units_must_be_of_the_slots_kind(tmp_path):
    pool = _pool(tmp_path)
    got, problems = pop.candidates(pop.PopulationAnswer(slots=[_a(pop.WEIGHT, 68.2, AGE, "years")]), pool)
    assert problems and "give the unit" in problems[0] and _by(got)[pop.WEIGHT][0].value is None


def test_population_database_must_match_the_quotes_words(tmp_path):
    pool = _pool(tmp_path)
    answer = pop.PopulationAnswer(slots=[_a(pop.POPULATION, "European_ICRP_2002", SUBJECTS)])
    _, problems = pop.candidates(answer, pool)
    assert problems == [f"{pop.POPULATION}: the quote's words match Japanese_Population, not European_ICRP_2002"]
    answer = pop.PopulationAnswer(slots=[_a(pop.POPULATION, "European_ICRP_2002", AGE)])
    _, problems = pop.candidates(answer, pool)
    assert "names no ethnicity" in problems[0]
    _, problems = pop.candidates(pop.PopulationAnswer(slots=[_a(pop.POPULATION, "Martian", SUBJECTS)]), pool)
    assert "human population databases" in problems[0]


def test_species_other_than_human_and_the_family_slot_are_refused(tmp_path):
    pool = _pool(tmp_path)
    answer = pop.PopulationAnswer(slots=[_a(pop.SPECIES, "Rat", SUBJECTS), _a(pop.FAMILY, 1, SUBJECTS)])
    got, problems = pop.candidates(answer, pool)
    assert any("only Human" in p for p in problems) and any("reference individual" in p for p in problems)
    assert pop.FAMILY not in _by(got)


def test_number_of_subjects_is_a_whole_number_in_its_quote(tmp_path):
    pool = _pool(tmp_path)
    _, problems = pop.candidates(pop.PopulationAnswer(slots=[_a(pop.SUBJECTS, 12.5, SUBJECTS)]), pool)
    assert "whole number" in problems[0]
    _, problems = pop.candidates(pop.PopulationAnswer(slots=[_a(pop.SUBJECTS, 13, SUBJECTS)]), pool)
    assert "not in its quote" in problems[0]


def test_a_quote_not_in_the_file_is_sent_back_and_fixed(tmp_path):
    store = _store(tmp_path, "p.md", PROTOCOL)
    bad = {"slots": [_a(pop.AGE, 32.5, "Mean age was 32.5 years", "years")]}
    bad["slots"][0]["quote"] = "Mean age 32.5 y"
    model = Scripted([bad, {"slots": [MEAN_AGE]}])
    got = _by(pop.run_population(store, model, actor="user:m"))
    assert "the quote is not in p.md" in model.seen[0] and model.seen[-1] == "saved"
    assert got[pop.AGE][0].value == 32.5


@pytest.mark.parametrize(("quote", "share"), [
    ("Of 40 subjects, 22 were women.", 55.0),                      # one sex's count and the total
    ("Of the 40 subjects, 58% of the subjects were male.", 42.0),  # a percentage, words between
    ("20 subjects (12 men) took part.", 40.0),
    ("Male 8 (66.7%), Female 4 (33.3%)", 33.3),                    # a demographics table row
    ("24 healthy male volunteers took part.", 0.0),
])
def test_sex_split_from_counts_and_percentages(quote, share):
    shares, how = pop._stated_shares(quote)
    assert any(abs(s - share) <= 0.05 for s in shares) and how


@pytest.mark.parametrize("quote", ["Mean age 30 years in women; 8 men enrolled.", "20 mg in men and 10 mg in women."])
def test_an_age_or_a_dose_by_a_sex_is_no_head_count_and_no_one_sex_study(quote):
    assert pop._stated_shares(quote) == (set(), "")


@pytest.mark.parametrize(("quote", "mean", "spread"), [
    ("Age, mean ± SD: 32.5 ± 4.1 years", 32.5, 4.1),
    ("Weight (kg) mean/SD 68.2/9.1", 68.2, 9.1),
    ("Age 30 (S.D. 4.1) years", 30, 4.1),
])
def test_the_mean_survives_and_the_spread_is_masked(quote, mean, spread):
    from modeler_agents.slots import misread
    masked = pop._masked(quote)
    assert misread.stated_in(mean, masked) and not misread.stated_in(spread, masked)


def test_an_ethnicity_inside_another_word_and_an_age_bound_as_study_size_are_refused(tmp_path):
    text = "# Subjects\n\nTwelve Caucasian subjects.\n\nHealthy volunteers aged 18–45 years took part.\n"
    pool = _pool(tmp_path, text)
    answer = pop.PopulationAnswer(slots=[_a(pop.ETHNICITY, "Asian", "Twelve Caucasian subjects."),
                                         _a(pop.SUBJECTS, 45, "Healthy volunteers aged 18–45 years took part.")])
    got, problems = pop.candidates(answer, pool)
    assert len(problems) == 2 and _by(got)[pop.ETHNICITY][0].value is None and _by(got)[pop.SUBJECTS][0].value is None


def test_a_unit_other_than_pk_sims_is_left_to_a_person(tmp_path):
    text = "# Subjects\n\nMean age 18 months; mean weight 154 lbs.\n"
    pool = _pool(tmp_path, text)
    quote = "Mean age 18 months; mean weight 154 lbs."
    got, problems = pop.candidates(pop.PopulationAnswer(slots=[_a(pop.AGE, 18, quote, "months"),
                                                               _a(pop.WEIGHT, 154, quote, "lbs")]), pool)
    assert len(problems) == 2 and all("give the unit" in p for p in problems)
    assert _by(got)[pop.AGE][0].value is None and _by(got)[pop.WEIGHT][0].value is None


def _eth(tmp_path, quote: str, value: str, slot: str = pop.ETHNICITY):
    pool = _pool(tmp_path, f"# Subjects\n\n{quote}\n")
    return pop.candidates(pop.PopulationAnswer(slots=[_a(slot, value, quote)]), pool)


@pytest.mark.parametrize("quote", ["Subject 012  M  34  Asian  71 kg", "| 12 | Asian | 34 | 71 |", "Subject ID 12: Asian"])
def test_a_subject_listing_row_is_not_the_studys_ethnicity(tmp_path, quote):
    got, problems = _eth(tmp_path, quote, "Asian")
    assert "one subject's record" in problems[0] and _by(got)[pop.ETHNICITY][0].value is None


def test_a_demographics_summary_gives_the_majority_with_the_mix_stated(tmp_path):
    got, problems = _eth(tmp_path, "Race: White 18 (75 %), Asian 6 (25 %)", "White")
    c = _by(got)[pop.ETHNICITY][0]
    assert not problems and c.value == "White" and "white 18 (75 %)" in c.reason and "asian 6 (25 %)" in c.reason
    got, problems = _eth(tmp_path, "Race: White 18 (75 %), Asian 6 (25 %)", "Asian")
    assert "majority is" in problems[0] and _by(got)[pop.ETHNICITY][0].value is None


def test_a_tie_in_the_demographics_is_a_persons_call(tmp_path):
    got, problems = _eth(tmp_path, "White 12 (50 %), Asian 12 (50 %)", "White")
    assert "no single majority" in problems[0] and _by(got)[pop.ETHNICITY][0].value is None


def test_a_stated_population_gives_its_ethnicity(tmp_path):
    got, problems = _eth(tmp_path, "Twenty healthy Japanese volunteers were enrolled.", "Japanese")
    assert not problems and _by(got)[pop.ETHNICITY][0].value == "Japanese"


@pytest.mark.parametrize("quote,value", [("20 Caucasian and 4 Asian subjects", "Caucasian"), ("75 % White, 25 % Asian", "White"),
                                         ("24 subjects: 20 White, 4 Asian", "White"),
                                         ("White 18 (75 %), Asian 25 %, Other 1", "White")])
def test_count_first_and_percent_first_summaries_give_the_majority(tmp_path, quote, value):
    got, problems = _eth(tmp_path, quote, value)
    assert not problems and _by(got)[pop.ETHNICITY][0].value == value
    minority = "Asian"
    got, problems = _eth(tmp_path, quote, minority)
    assert "majority is" in problems[0] and _by(got)[pop.ETHNICITY][0].value is None


def test_a_negated_group_is_not_its_positive(tmp_path):
    got, problems = _eth(tmp_path, "Non-White 20 (80 %), White 5 (20 %)", "White")
    assert problems and _by(got)[pop.ETHNICITY][0].value is None


def test_a_mix_with_a_group_lacking_a_number_is_left_to_a_person(tmp_path):
    got, problems = _eth(tmp_path, "Subjects were mostly Japanese, some Asian, 12 in all", "Japanese")
    assert problems and _by(got)[pop.ETHNICITY][0].value is None


@pytest.mark.parametrize("quote", ["Healthy Japanese male subject 20-45 years", "Each subject 18 to 45 years was Japanese",
                                   "| 24 | Japanese |", "Japanese subject 30 years old"])
def test_study_level_quotes_with_numbers_are_not_a_subjects_record(tmp_path, quote):
    got, problems = _eth(tmp_path, quote, "Japanese")
    assert not problems and _by(got)[pop.ETHNICITY][0].value == "Japanese"


def test_a_row_below_a_table_header_and_the_population_slot_are_refused(tmp_path):
    _, problems = _eth(tmp_path, "| Sex | Race | Age |\n| 12 | Asian | 34 |", "Asian")
    assert "one subject's record" in problems[0]
    _, problems = _eth(tmp_path, "Subject 012 Japanese", "Japanese_Population", pop.POPULATION)
    assert "one subject's record" in problems[0]
