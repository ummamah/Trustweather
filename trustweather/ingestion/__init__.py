"""Ingestion connectors for weather, disaster alerts, citizen, and social feeds."""
from trustweather.ingestion.base import BaseConnector
from trustweather.ingestion.open_meteo import OpenMeteoConnector
from trustweather.ingestion.openweather import OpenWeatherConnector
from trustweather.ingestion.nasa_eonet import NASAEonetConnector
from trustweather.ingestion.gdelt_reliefweb import ReliefWebConnector
from trustweather.ingestion.replay_connector import ReplayConnector

__all__ = [
    "BaseConnector",
    "OpenMeteoConnector",
    "OpenWeatherConnector",
    "NASAEonetConnector",
    "ReliefWebConnector",
    "ReplayConnector",
]

