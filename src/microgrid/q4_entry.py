"""Guard against reselecting update hours on evaluation data."""

Q43_RESELECT_WARNING = (
    "Q4.3 --select-on-january re-selects U from January. "
    "After alpha/U freeze, annual replay must pass explicit --hours "
    "and must not call this flag."
)
