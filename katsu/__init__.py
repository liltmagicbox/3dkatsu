"""katsu: 파이썬 고성능 엔진. 파이썬은 지휘, 배열과 GPU가 연주."""
import OpenGL

# PyOpenGL 설정은 OpenGL.GL을 처음 import하기 전에 해야 한다. katsu의 모든 모듈은
# 이 패키지를 거쳐 import되므로 여기가 그 자리다.
OpenGL.ERROR_CHECKING = False   # 호출마다 glGetError를 부르지 않는다
OpenGL.ERROR_LOGGING = False
OpenGL.ERROR_ON_COPY = True     # numpy 배열이 몰래 복사되면 예외로 알려 달라

__version__ = "0.1.0.dev0"
