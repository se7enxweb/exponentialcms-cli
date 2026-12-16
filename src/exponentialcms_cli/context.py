"""What a command runs with: settings, the chosen profile, the output, and (when needed) the site."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Dict, Optional

from exponentialcms_cli.config import Config, Profile, State
from exponentialcms_cli.nav import Nav
from exponentialcms_cli.output import Out

if TYPE_CHECKING:
    from exponentialcms_cli.api import Site


class Ctx:
    def __init__(self, config: Optional[Config] = None, out: Optional[Out] = None) -> None:
        self.config = config or Config.load()
        self.out = out or Out()
        self.profile_name: Optional[str] = None
        self.language: Optional[str] = None
        self.interactive = False  # inside `exp shell`
        self._site: Optional[Site] = None
        self._nav: Optional[Nav] = None
        self._state: Optional[State] = None
        self.variables: Dict[str, str] = {}

    @property
    def profile(self) -> Profile:
        profile = self.config.profile(self.profile_name)
        if self.language:
            profile = dataclasses.replace(profile, language=self.language)
        return profile

    @property
    def site(self) -> Site:
        if self._site is None or self._site.profile.name != self.profile.name:
            from exponentialcms_cli.api import Site

            self._site = Site(self.profile)
            self._nav = None
            self._state = None
        return self._site

    @property
    def state(self) -> State:
        if self._state is None or self._state.profile != self.profile.name:
            self._state = State(self.profile.name)
        return self._state

    @property
    def nav(self) -> Nav:
        if self._nav is None or self._nav.site is not self.site:
            self._nav = Nav(self.site, self.state, self.config.bookmarks.setdefault(self.profile.name, {}))
        return self._nav

    def reset(self) -> None:
        """Forget the site connection (after `site use`, `auth login`, a profile change)."""
        self._site = None
        self._nav = None
        self._state = None
