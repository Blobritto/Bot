from broker_api import BrokerAPI

class AccountAPI:
    def __init__(self, broker: BrokerAPI):
        self.broker = broker

    def get_info(self):
        return self.broker.get_account_info()
