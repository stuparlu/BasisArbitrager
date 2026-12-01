from pydantic import BaseModel


class CollectorSwitch(BaseModel):
    collecting: bool


class SettingsPatch(BaseModel):
    values: dict
