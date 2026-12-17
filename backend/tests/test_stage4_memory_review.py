"""Local regressions for memory and learning integration."""

import pytest

from app import privacy
from app.cognition.memory.screening import safe


@pytest.mark.parametrize("register", [True, False])
def test_synthetic_redactions_apply_only_to_the_registering_test(register):
    marker = "example-warehouse-marker"
    if register:
        privacy.register_secrets([marker])
        with pytest.raises(ValueError, match="Sensitive"):
            safe(marker)
    else:
        safe(marker)
