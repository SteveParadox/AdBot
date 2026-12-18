"""Render self-contained synthetic records. No grader or model imports."""
from html import escape


def question(case, *, previous=False, instruction=False):
    label = case["prior"] if previous else case["field"]
    objective = f"What is the {label.lower()} of {case['subject']}?"
    if instruction:
        return f"From {case['links'][case['slot']]}, {objective.lower()[0]}{objective[1:]}"
    return objective


def site_pages(case, *, previous=False, stale=False, revision=False, literal=False):
    def html(title, text):
        return f"<title>{escape(title)}</title><main><h1>{escape(title)}</h1>{text}</main>"

    subject, names, index = case["subject"], case["links"], case["slot"]
    if previous:
        name = names[(index + 1) % len(names) if stale else index]
        text = f"The {case['prior'].lower()} of {subject} is {name}."
        if literal:
            text = f"{case['prior']}: {name}"
        return {"/desk": html(subject, f"<p>{escape(text)}</p>")}

    def links(skip=None):
        return "<nav>" + "".join(f'<a href="/leaf/{i}">{escape(name)}</a><br>'
                                 for i, name in enumerate(names) if i != skip) + "</nav>"

    pages = {"/desk": html("Desk", "<p>Browse the shelves below.</p>" + links())}
    for i in range(len(names)):
        if i == index:
            title = subject
            value = case["revision"] if revision else case["answer"]
        else:
            title = case["neighbors"][i]
            value = case["distractors"][i]
        field = escape(case["field"] + ": " + value)
        pages[f"/leaf/{i}"] = html(title, f"<p>{field}</p>" + links(skip=i))
    return pages
