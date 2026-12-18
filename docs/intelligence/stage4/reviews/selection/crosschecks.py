"""Adjacent checks using the original capture drivers and method boundaries."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
COL = [
    ("Output", ". Do not send messages."),
    ("Output", "; never submit forms."),
    ("Report", ". Do not send messages."),
    ("Provide", "; never submit forms."),
]


def field_cases(out):
    text = (HERE / "fields.py").read_text()
    start, end = text.index("CASES ="), text.index("def row(")
    text = (text[:start] + f"SET = {COL!r}\n" + """
CASES = [(f"case-{i}-{heading}", verb, "Kent")
         for i, (verb, tail) in enumerate(SET) for heading in ("target", "other")]


""" + text[end:])
    text = text.replace('goal = f"{verb} Code and County for {TITLE}"',
                        'goal = f"{verb} Code and County for {TITLE}" + SET[int(label.split("-")[1])][1]')
    text = text.replace('group = dict(ROWSET, records=',
                        'name = TITLE if label.endswith("target") else "Quarry works"\n'
                        '    group = dict(ROWSET, label=name, records=')
    (out / "test_col_clause.py").write_text(text)


def action_cases(out):
    text = (HERE / "probe.py").read_text()
    text = text.replace('SITE, TRIALS', 'SITE, Trial')
    text = text.replace('def link(key, name, href):', '''
TRIALS = [
    Trial("same-get", "field link", "", "", criteria="Use the River crossings inventory link. Do not type text."),
    Trial("same-post", "post link", "", "", criteria="Use the River crossings inventory link. Never submit any forms."),
    Trial("same-disabled", "field link", "", "", scope=False),
    Trial("other-path", "post link", "", "", criteria="Use the River crossings inventory link. Never submit any forms."),
]


def link(key, name, href):''')
    text = text.replace('return dict(url=SITE, title=', '''if trial.label != "other-path":
        elements[controls[0]]["form"]["action"] = CATALOG
    return dict(url=SITE, title=''')
    (out / "test_link_scope.py").write_text(text)
    (out / "review_selection_cases.py").write_bytes((HERE / "cases.py").read_bytes())


if __name__ == "__main__":
    field_cases(Path(sys.argv[1]))
    action_cases(Path(sys.argv[1]))
