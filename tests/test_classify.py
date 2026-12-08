"""Classifier cases, mostly real sentences seen in employer postings (November 2026)."""
import pytest

from pipeline import classify as c

S27 = ["Summer 2027"]


@pytest.mark.parametrize("sentence,expected", [
    ("Current university student graduating between September 2027 – July 2028 that is pursuing a Computer Science degree",
     {"from": "2027-09", "to": "2028-07"}),
    ("Graduating in winter of 2027 or spring/summer of 2028", {"from": "2027-12", "to": "2028-12"}),
    ("Must graduate by August 2028", {"from": None, "to": "2028-08"}),
    ("Excellent academic background from a rigorous computer science or engineering program graduating in Fall 2027 or later",
     {"from": "2027-12", "to": None}),
    ("Pursuing a bachelor’s degree in Finance on track to graduate in December 2028 or Spring 2029.", {"from": "2028-12", "to": "2029-12"}),
    ("BA/BS Graduation Year: Winter 2027 or Spring/Summer 2028.", {"from": "2027-12", "to": "2028-12"}),
    ("Graduation date in Fall 2027, Spring 2028, Summer 2028, Fall 2028, Spring 2029 or Summer 2029.", {"from": "2027-12", "to": "2029-12"}),
    ("Are pursuing a degree with an expected graduation date between December 2027 and June 2028", {"from": "2027-12", "to": "2028-06"}),
    ("Candidates for this off-cycle internship should be graduating in 2027", {"from": "2027-01", "to": "2027-12"}),
])
def test_grad_window(sentence, expected):
    assert c.grad_window(sentence) == expected


def test_no_window_without_graduation_context():
    assert c.grad_window("Our 2027 summer internship runs from June 2027 to August 2027.") is None


@pytest.mark.parametrize("sentence,years,alt", [
    ("Must be a freshmen or sophomore student studying Operations, Finance, or related programs.", [2029, 2030], [2031]),
    ("Internship candidates must have successfully completed their freshman year of university/college studies and are returning to school for their sophomore year to qualify for this internship.",
     [2029, 2030], [2031]),
    ("This program is open to rising sophomores and rising juniors.", [2029, 2030], []),
    ("In your penultimate year of study in mathematics, physics, or a related field", [2028], []),
    ("Open to current juniors.", [2028], [2029]),
])
def test_standing_summer_2027(sentence, years, alt):
    got, got_alt = c.standing_years(sentence, S27)
    assert got == years and got_alt == alt


def test_standing_needs_a_term_and_student_context():
    assert c.standing_years("Open to sophomores.", []) == ([], [])
    assert c.standing_years("Our juniors team ships features.", S27) == ([], [])


def test_eligibility_reads_evidence_with_quotes():
    text = ("About us. We build things.\nQualifications\n"
            "- Must be a freshmen or sophomore student studying Operations, Finance, Engineering, or related programs.\n"
            "- At this time, Wellmark is not considering applicants for this position that require any type of immigration sponsorship now or in the future.\n"
            "- The pay range is $22.00 - $25.00 per hour.\n")
    e = c.eligibility(text, S27)
    assert e["standing"] == [2029, 2030] and "freshmen or sophomore" in e["standing_q"]
    assert e["sponsor"] == "none" and e["pay"] == "$22.00 - $25.00 per hour"


@pytest.mark.parametrize("sentence,kind", [
    ("Currently pursuing a PhD degree in Computer Science, Machine Learning, or a related technical field", "phd"),
    ("Currently enrolled in a full-time MBA program", "masters"),
    ("This role is intended for current high school students graduating in 2027 or later.", "high_school"),
])
def test_degree(sentence, kind):
    assert c.eligibility(sentence + ".", S27)["degree"] == kind


def test_degree_not_misread_when_bachelors_also_allowed():
    e = c.eligibility("Currently enrolled in a PhD or Bachelor's program in Computer Science.", S27)
    assert "degree" not in e


@pytest.mark.parametrize("sentence,flag", [
    ("U.S. citizenship is required for this role.", "citizen"),
    ("We are unable to sponsor work visas for this role.", "none"),
    ("Candidates must be authorized to work in the US without the need for current or future visa sponsorship.", "none"),
    ("This position requires an active Secret clearance required at start.", "citizen"),
    ("We will provide visa sponsorship for this role.", "offered"),
])
def test_sponsorship(sentence, flag):
    assert c.eligibility(sentence, S27).get("sponsor") == flag


def test_all_years():
    e = c.eligibility("Students of all class years are welcome to apply.", S27)
    assert e.get("all_years") is True


@pytest.mark.parametrize("title,expected", [
    ("Software Engineering Intern (Summer 2027)", True), ("Summer Analyst – Investment Banking 2027", True),
    ("Co-op, Mechanical Engineering", True), ("Internal Audit Manager", False), ("Senior Software Engineer", False),
    ("International Tax Associate", False), ("Spring Insight Program 2027", True), ("Data Science Intern", True),
    ("Intern Program Manager", False), ("Senior Manager, Internship Programs", False),
])
def test_is_internship(title, expected):
    assert c.is_internship(title) is expected


@pytest.mark.parametrize("title,label", [
    ("Software Engineering Intern (Summer 2027)", ["Summer 2027"]), ("2027 Valuation Summer Intern", ["Summer 2027"]),
    ("Fall 2026/Summer 2027 Co-op", ["Fall 2026", "Summer 2027"]), ("Data Intern", []),
])
def test_terms(title, label):
    assert c.terms(title)[0] == label


@pytest.mark.parametrize("title,cat", [
    ("Quantitative Trader Intern", "quant"), ("Machine Learning Engineer Intern", "data"), ("Software Engineer Intern", "software"),
    ("FPGA Engineer Intern", "hardware"), ("Product Manager Intern", "product"), ("Product Designer Intern", "design"),
    ("Investment Banking Summer Analyst", "finance"), ("Marketing Intern", "marketing"), ("Mechanical Engineering Co-op", "engineering"),
    ("Corporate Strategy Intern", "consulting"), ("People Partner Intern", "business"), ("Clinical Research Intern", "research"),
])
def test_category(title, cat):
    assert c.category(title) == cat


def test_start_dates_are_not_read_as_graduation_dates():
    s = "Current student or recent graduate (degree completed within the last 12 months), looking for a 6-month internship starting in January 2027"
    assert c.grad_window(s) is None


def test_in_the_season_of_year():
    assert c.grad_window("Graduating in the Fall of 2027 or in the Spring of 2028") == {"from": "2027-12", "to": "2028-12"}


def test_all_years_with_a_preference():
    e = c.eligibility("Pursuing a Bachelor's degree in Computer Science (penultimate or final year ideal, though all years are welcome to apply).", S27)
    assert e["all_years"] is True and e.get("standing_pref") is True


@pytest.mark.parametrize("sentence,years", [
    ("A rising junior (graduating 2029) or senior (graduating 2028) in a U.S. college/university bachelor's degree program", [2028, 2029]),
    ("A rising college junior or senior pursuing a bachelor's degree and looking for business experience.", [2028, 2029]),
    ("Current class standing of sophomore or above (30 credits).", [2027, 2028, 2029]),
    ("We generally prioritize students entering the final year of their degree after the internship.", [2028]),
])
def test_standing_phrases(sentence, years):
    assert c.standing_years(sentence, S27)[0] == years


def test_graduate_program_years_are_not_undergraduate_years():
    assert c.standing_years("At this time, we are only accepting applications from first-year full-time MBA candidates.", S27) == ([], [])


def test_job_seniority_is_not_class_year():
    assert c.standing_years("The intern will present to senior leaders across the business while pursuing a degree.", S27) == ([], [])


def test_unrelated_class_of_is_not_a_window():
    e = c.eligibility("Dr. Myers was inducted into the Broadcasting+Cable Hall of Fame, Class of 2026, in recognition of his role.", S27)
    assert "window" not in e


def test_explicit_years_beat_inference():
    assert c.standing_years("Rising Junior or Senior graduating in 2027 or 2028", S27)[0] == [2027, 2028]


def test_pay_sentences_are_not_eligibility():
    s = "The hourly pay range for this internship is $30–$40 per hour, depending on the candidate's current standing in school (junior or senior)."
    assert c.standing_years(s, S27) == ([], [])


def test_rising_in_spring():
    assert c.standing_years("We are seeking rising seniors from accredited colleges.", ["Spring 2027"])[0] == [2028]


def test_title_degree_limits():
    assert c.title_degree("Corporate Business Development Intern - MBA") == "masters"
    assert c.title_degree("2027 PhD Quantitative Research Intern") == "phd"
    assert c.title_degree("Internship - Finance (Graduate)") == "masters"
    assert c.title_degree("Software Engineering Intern (BS/MS)") is None
    assert c.title_degree("New Graduate Intern") is None
    assert c.title_degree("Software Engineer Intern") is None


def test_pursuing_an_mba_is_a_degree_limit():
    out = c.eligibility("Currently enrolled at an accredited university, pursuing an MBA, and on track to graduate "
                               "no earlier than December 2027.", ["Summer 2027"])
    assert out["degree"] == "masters"


@pytest.mark.parametrize("title", ["Investment Fellow", "Summer Investment Analyst", "Winternship",
                                   "Operations Coordinator Intern", "Wintership 2027", "Product Manager Intern"])
def test_student_titles(title):
    assert c.is_internship(title)


@pytest.mark.parametrize("title", ["Senior Investment Fellow", "Full-time Investment Analyst", "VC Partner",
                                   "Internship Coordinator", "Operations Coordinator", "Investment Fellow - Full Time",
                                   "VP, Summer Investment Analyst Program", "Intern Program Manager"])
def test_unrelated_staff_titles(title):
    assert not c.is_internship(title)


def test_venture_signals_and_winter():
    assert c.terms("2027 Winternship")[0] == ["Winter 2027"]
    assert c.terms("Wintership 2027")[0] == ["Winter 2027"]
    for title in ("Venture Capital Intern", "VC Intern", "AI Venture Capital Investment Fellow"):
        assert c.category(title, hint="Software") == "vc"
    assert c.category("Investment Fellow", "Venture Capital", "Software") == "vc"
    assert c.category("Summer Investment Analyst", vc_firm=True) == "vc"
    assert c.category("Summer Investment Analyst") == "finance"
    assert c.category("Software Engineering Intern", vc_firm=True) == "software"
    assert c.category("Operations Coordinator Intern", vc_firm=True) == "business"
