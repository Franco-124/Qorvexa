"""The project that an admin selected for a read endpoint."""

import uuid
from typing import Annotated

from fastapi import Depends

from app.auth.dependencies import CurrentAdmin, Factory
from app.projects.service import get_project


async def _selected_project(project_id: uuid.UUID, _: CurrentAdmin, factory: Factory) -> uuid.UUID:
    """``project_id`` of the query, for a signed-in admin and a live project, else ``404``."""
    return (await get_project(factory, project_id)).id


SelectedProject = Annotated[uuid.UUID, Depends(_selected_project)]
