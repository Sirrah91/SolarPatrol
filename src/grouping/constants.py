"""Grouping Timing Constants."""

# Flare Timing Defaults (in seconds)
#: Quiet-Sun cadence
DT_SEC_QUIET_DEFAULT: float = float("nan")

#: FLARE cadence
DT_SEC_PRECURSOR_DEFAULT: float = 30.0  # before flare start
DT_SEC_IMPULSIVE_DEFAULT: float = 1.0  # start to peak
DT_SEC_DECAY_DEFAULT: float = 60.0  # peak to end
DT_SEC_POST_DECAY_DEFAULT: float = 120.0  # after flare end

#: Duration before/after FLARE event start to include in analysis window
DURATION_BEFORE_EVENT_DEFAULT: float = 300.0
DURATION_AFTER_EVENT_DEFAULT: float = 300.0

#: Other event cadence
DT_SEC_PRECURSOR_OTHER_DEFAULT: float = 30.0  # before event start
DT_SEC_OTHER_DEFAULT: float = 10.0  # during the event
DT_SEC_POST_DECAY_OTHER_DEFAULT: float = 30.0  # after event end

#: Duration before/after OTHER event start to include in analysis window
DURATION_BEFORE_EVENT_OTHER_DEFAULT: float = 300.0
DURATION_AFTER_EVENT_OTHER_DEFAULT: float = 300.0
