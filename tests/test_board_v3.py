import ctypes as c
import os
import unittest
from pathlib import Path

class PixelFixture(unittest.TestCase):
    @unittest.skipUnless(os.name=='posix','OpenCV binary targets the isolated Linux environment')
    def test_real_board_and_blank_control(self):
        root=Path(__file__).resolve().parents[1]/'v3'
        lib=c.CDLL(str(root/'bin/board.so'))
        pixels=(c.c_ubyte*(640*480))()
        pose=(c.c_double*4)()
        self.assertEqual(lib.detect_board(pixels,640,480,pose),0)
        self.assertEqual(lib.load_image(os.fsencode(root/'left01.jpg'),pixels,640,480),1)
        self.assertEqual(lib.detect_board(pixels,640,480,pose),1)
        self.assertTrue(0<pose[2]<2 and 0<=pose[3]<3)
