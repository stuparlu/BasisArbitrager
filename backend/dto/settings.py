from pydantic import BaseModel


class CollectorSwitch(BaseModel):
    collecting: bool


class FeedSwitch(BaseModel):
    enabled: bool


class SettingsPatch(BaseModel):
    values: dict
