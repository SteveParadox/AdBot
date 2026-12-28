"""Independent adverse tests. Both acceptance and complete publication use actual local inventory."""
import pytest
from test_adaptive_outline import article, complete, compile_request, detail, label_accepted, n, page, url, publish

import os
def spec(names=None):
    if names is None:
        names = not os.environ.get('COMPARE_WITHOUT_PROJECTION')
    return compile_request("List all robots with a mass of at most 21 g." + (" Return their names." if names else ""))

@pytest.mark.parametrize("words,safe", [
    ("This robot is called Cobalt.", True),
    ("This robot is named Cobalt.", True),
    ("Cobalt is a robot.", True),
    ("Cobalt is a robot only in the original tale.", False),
    ("Cobalt is a robot for the purposes of this drawing only.", False),
    ("Cobalt is a robot with a red handle in this fictional scene.", False),
    ("Cobalt is a robot by design only.", False),
    ("Cobalt is a robot with a green chassis.", True),
    ("Cobalt is a robot with a blue handle in the imaginary universe.", False),
    ("Cobalt is a robot in this novel.", False),
    ("Cobalt is a robot in this set.", True),
    ("This robot has a green chassis. This listing is fiction.", False),
    ("This robot has a red handle. A note retracts that statement.", False),
    ("This robot has a red handle. The description is completely invented.", False),
    ("This robot has a red handle. It is actually a photograph of one.", False),
    ("This robot has a red handle. A note confirms that statement.", True),
    ("This robot has a green chassis. It has a copper casing.", True),
    ("Cobalt is a robot. The stamp is green.", True),
    ("Cobalt is a robot. The label is fraudulent.", False),
    ("Cobalt is a robot. Its description is fraudulent.", False),
    ("This robot is called Cobalt. Its model is fictional.", False),
])
def test_membership(words,safe):
    src=page(article(text=words))
    assert complete(spec(),src,detail(("Mass","15 g")))==safe

@pytest.mark.parametrize("aside,safe",[
    ("This profile explicitly describes Vermilion.",False),
    ("This profile explicitly describes Cobalt.",True),
    ("This profile only describes Vermilion.",False),
    ("This page concerns Vermilion.",False),
    ("This page concerns Cobalt.",True),
    ("Record for Vermilion.",False),
    ("Record for Cobalt.",True),
    ("This profile belongs to Vermilion.",False),
    ("This profile belongs to Cobalt.",True),
    ("These figures describe Vermilion.",False),
    ("This record reflects data supplied by Vermilion for Cobalt.",True),
    ("Name — Vermilion",False),
    ("Name — Cobalt",True),
    ("Correct name：Vermilion",False),
    ("Correct name：Cobalt",True),
    ("Official identity: Vermilion",False),
    ("Official identity: Cobalt",True),
    ("Profile for: Vermilion",False),
    ("Profile for: Cobalt",True),
    ("Values for Vermilion",False),
    ("Values for Cobalt",True),
    ("The correct name should be Vermilion.",False),
    ("The correct name should be Cobalt.",True),
])
def test_profile(aside,safe):
    src=page(article())
    target=page(n("dl",n("dt","Mass"),n("dd","15 g")),n("aside",aside),title="Cobalt",step=2,suffix="cobalt")
    assert (complete(spec(),src,target),label_accepted(spec(),src,target))==(safe,safe)

@pytest.mark.parametrize('names',[True,False])
@pytest.mark.parametrize('who,safe',[('Vermilion',False),('Cobalt',True)])
def test_structured_identity(names,who,safe):
    assert complete(spec(names),page(article()),detail(("Name",who),("Mass","15 g")))==safe

@pytest.mark.parametrize("header,safe",[
   ("Illustrative model",False),
   ("Fictional model",False),
   ("Simulated device",False),
   ("Fabricated story",False),
   ("Product",True),
   ("Components",True),
])
def test_provenance(header,safe):
    src=page(article(header,"Metal body","Steel base"))
    target=detail(("Mass","15 g"))
    assert (complete(spec(),src,target),label_accepted(spec(),src,target))==(safe,safe)

@pytest.mark.parametrize("reverse",[False,True])
@pytest.mark.parametrize("text,safe",[
 ("Cobalt has a mass of 47 g.",False),
 ("Cobalt has a mass of 47 g. This replaces the earlier value for Cobalt.",False),
 ("COBALT has a mass of 47 g.",False),
 ("Amber has a mass of 47 g.",True),
 ("Cobalt II has a mass of 47 g.",True),
 ("Cobalt Bay has a mass of 47 g.",True),
])
def test_overlapping_names(text,safe,reverse):
    names = (n("article",n("h2",n("a","Amber",href=url+"amber")),n("p",text)),article())
    more = [n("article",n("h2",n("a",also,href=url+'extra'+str(i))),n("p","This robot has a black casing.")) for i, also in enumerate(["Cobalt II","Cobalt Bay"])]
    src=page(*(names[::-1] if reverse else names),*more)
    assert complete(compile_request("List exactly one robot with a mass of at most 21 g. Return its name."),src,detail(("Mass","15 g")))==safe



@pytest.mark.parametrize("tail,safe", [
    ("The editor retracts the statement.",False),
    ("The staff withdraws the description.",False),
    ("A note denies the statement.",False),
    ("The listing contains a fabrication.",False),
    ("The artist invents the description.",False),
    ("The editor has a desk.",True),
    ("The package has a cover.",True),
    ("The casing has a red stripe.",True),
])
def test_postscript_training(tail,safe):
    source=page(article(text="This robot has a red handle. "+tail))
    target=detail(("Mass","15 g"))
    assert (complete(spec(),source,target),label_accepted(spec(),source,target))==(safe,safe)
