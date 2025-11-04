from broker_api import BrokerAPI

class PositionsAPI:
    def __init__(self, broker: BrokerAPI):
        self.broker = broker

    def get_open_positions(self):
        return self.broker.get_open_positions()
