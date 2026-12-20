"""Max on a call: LiveKit carries it, Deepgram hears, Sarvam opens, the backend answers, Cartesia speaks."""

import os

# A worker joins only the calls that ask for it by name. A second copy running somewhere else needs its own
# name, or it would answer this one's calls.
AGENT_NAME = os.environ.get("MAX_AGENT_NAME", "max-concierge")
