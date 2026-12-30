import os

from amazonepub.agents import cover_agent, epub_agent, research_agent, writing_agent

AGENTS = {
    "research": research_agent,
    "writing": writing_agent,
    "cover": cover_agent,
    "epub": epub_agent,
}

agent = AGENTS[os.environ.get("AGENT_KIND", "research")]
