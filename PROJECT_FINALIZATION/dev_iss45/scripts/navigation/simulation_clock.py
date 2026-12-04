"""Keep rclpy Humble's simulation clock independent of control/map callbacks.

Humble's TimeSource creates /clock in the default mutually exclusive group.
Move that existing subscription, preserving the TimeSource and acquisition
clock; never synthesize simulation time from wall-clock receipt.
"""
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup


def isolate_simulation_clock(node):
    source = node._time_source  # Humble has no public callback-group option.
    subscription = source._clock_sub
    if subscription is None:
        if node.get_parameter('use_sim_time').value:
            raise RuntimeError('Simulation clock subscription unavailable')
        return
    group = MutuallyExclusiveCallbackGroup()
    group.add_entity(subscription)
    subscription.callback_group = group
    node._simulation_clock_group = group
