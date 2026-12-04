"""/clock progresses while the default control group is deliberately busy."""
import threading
import time
from pathlib import Path
import sys
import pytest
rclpy=pytest.importorskip('rclpy')
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.executors import MultiThreadedExecutor
from rosgraph_msgs.msg import Clock
from std_msgs.msg import Bool
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/navigation'))
from simulation_clock import isolate_simulation_clock


def test_clock_not_starved_by_a_blocked_default_callback():
    rclpy.init()
    node=Node('clock_isolation_regression',parameter_overrides=[Parameter('use_sim_time',value=True)])
    publisher_node=Node('clock_isolation_publisher')
    isolate_simulation_clock(node)
    busy=threading.Event();release=threading.Event()
    def block(msg):
        busy.set();release.wait(3.)
    _subscription=node.create_subscription(Bool,'/test_block_clock',block,10)  # kept alive
    clock_pub=publisher_node.create_publisher(Clock,'/clock',10)
    trigger=publisher_node.create_publisher(Bool,'/test_block_clock',10)
    executor=MultiThreadedExecutor(num_threads=3);executor.add_node(node);executor.add_node(publisher_node)
    thread=threading.Thread(target=executor.spin);thread.start()
    try:
        deadline=time.monotonic()+3
        while not busy.is_set() and time.monotonic()<deadline:
            trigger.publish(Bool(data=True));time.sleep(.02)
        assert busy.is_set()
        message=Clock();message.clock.sec=77
        deadline=time.monotonic()+1
        while node.get_clock().now().nanoseconds!=77_000_000_000 and time.monotonic()<deadline:
            clock_pub.publish(message);time.sleep(.01)
        assert node.get_clock().now().nanoseconds==77_000_000_000
        assert not release.is_set()  # default callback is still blocked
    finally:
        release.set();executor.shutdown();thread.join(3.)
        node.destroy_node();publisher_node.destroy_node();rclpy.shutdown()
