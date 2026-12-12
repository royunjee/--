"""메인 사진 배경 제거 (rembg · 무료 · 내 맥에서 처리). 처음 한 번 모델(약 170MB)을 내려받아요.
설치(선택): ~/ShopAuto/.venv/bin/pip install "rembg[cpu]"   ← 설치 안 했으면 이 기능은 '연결 필요'로 표시.
주의: 배경을 지운 사진은 내 맥에만 있어서, 상세페이지 미리보기·상세 이미지·영상에는 쓰이지만 쿠팡 등록 사진 주소로는 원본을 그대로 써요."""
import io
from pathlib import Path


def available():
    try:
        import rembg  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def remove_to_white(img, remover=None):
    """PIL 이미지 → 배경을 흰색으로 바꾼 PIL 이미지."""
    from PIL import Image
    if remover is None:
        from rembg import remove as remover
    cut = remover(img)
    if not isinstance(cut, Image.Image):
        cut = Image.open(io.BytesIO(cut))
    cut = cut.convert('RGBA')
    bg = Image.new('RGBA', cut.size, (255, 255, 255, 255))
    bg.alpha_composite(cut)
    return bg.convert('RGB')


def process(src, out_path, loader, remover=None):
    """사진 주소 → 배경 제거 → JPG 저장. 반환 저장 경로."""
    img = loader(src)
    out = remove_to_white(img, remover)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_path, quality=92)
    return out_path


def cutout(src_path, out_path, remover=None):
    """v117 디자인 제작실 '누끼': 사진 파일 → 배경을 투명하게 지운 PNG."""
    from PIL import Image
    if remover is None:
        from rembg import remove as remover
    cut = remover(Image.open(src_path).convert('RGB'))
    if not isinstance(cut, Image.Image):
        cut = Image.open(io.BytesIO(cut))
    cut.convert('RGBA').save(out_path, 'PNG')
    return Path(out_path)
