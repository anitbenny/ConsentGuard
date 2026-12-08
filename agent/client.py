"""An order agent is a holder with its own key and order_status consent."""
from experiments.bootstrap import HolderClient


class AgentClient(HolderClient):
    def __init__(self, world, pid="P001"):
        super().__init__(world, "agent")
        self.pid = pid

    async def obtain_consent(self):
        return await self.world.give_consent(self.pid, "order_status", self)

    async def order_status(self):
        return await self.call("delivery", self.pid, "order_status", ["order_status"])
