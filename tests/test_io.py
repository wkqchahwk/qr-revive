import numpy as np

from qr_revive.imageio import imread, imwrite


def test_unicode_path_roundtrip(tmp_path):
    d = tmp_path / "unicodé-path" / "photos"
    d.mkdir(parents=True)
    p = d / "qr-photo.png"
    img = np.zeros((32, 32), np.uint8)
    img[8:24, 8:24] = 255
    assert imwrite(p, img)
    back = imread(p, 0)
    assert back is not None
    assert back.shape == img.shape
    assert int(back[16, 16]) == 255
