"""Connector registry for P0 open APIs."""

from aggregator.connectors.dealledger import DealLedgerConnector
from aggregator.connectors.empire_flippers import EmpireFlippersConnector
from aggregator.connectors.trustmrr import TrustMRRConnector

__all__ = [
    "DealLedgerConnector",
    "EmpireFlippersConnector",
    "TrustMRRConnector",
]
