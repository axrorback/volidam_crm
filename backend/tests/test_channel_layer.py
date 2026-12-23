from channels_redis.core import RedisChannelLayer

from config.settings import base


def test_redis_read_timeout_outlasts_the_wait_of_an_idle_websocket():
    layer = RedisChannelLayer(**base.CHANNEL_LAYERS["default"]["CONFIG"])
    assert layer.create_pool(0).connection_kwargs["socket_timeout"] > layer.brpop_timeout
