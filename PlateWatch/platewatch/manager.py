"""Starts and stops everything that runs in the background: the agents, the desk link, the Excel saver."""

from __future__ import annotations

import logging

from . import db
from .agents import AGENTS
from .desk import DeskBridge
from .events import EventBus
from .excel import ExcelSaver
from .relay import Sender

log = logging.getLogger("platewatch")


class Manager:
    def __init__(self, *, start_agents: bool = True):
        self.bus = EventBus()
        self.start_agents = start_agents
        self.agents = {}
        self.desk = None
        self.excel = None
        self.sender = None
        self.started = False

    def start(self) -> None:
        if self.started:
            return
        db.init()
        db.close_stale_runs()
        self.agents = {site: cls(self) for site, cls in AGENTS.items()}
        self.desk = DeskBridge(self)
        self.excel = ExcelSaver(self)
        self.sender = Sender(self)
        if self.start_agents:
            for agent in self.agents.values():
                agent.start()
            self.excel.start()
            self.sender.start()
        self.desk.start()
        self.started = True
        log.info("PlateWatch started with %d agents", len(self.agents))

    def stop(self) -> None:
        for agent in self.agents.values():
            agent.stop()
        if self.desk:
            self.desk.stop()
        if self.excel:
            self.excel.stop()
        if self.sender:
            self.sender.stop()
        for agent in self.agents.values():
            if agent.is_alive():
                agent.join(timeout=5)

    def agent_status(self) -> list[dict]:
        out = []
        for site, agent in self.agents.items():
            st = agent.status()
            st["activity"] = db.activity(site)
            out.append(st)
        return out
