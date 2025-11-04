from broker_api import BrokerAPI

class OrdersAPI:
    def __init__(self, broker: BrokerAPI):
        self.broker = broker

    def place_market_order(self, side):
        return self.broker.place_order(side=side, order_type="Market")

    def close_all(self):
        return self.broker.close_all_positions()
