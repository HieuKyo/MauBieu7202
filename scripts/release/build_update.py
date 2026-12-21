"""Tạo gói cập nhật cho máy LAN (chạy trên máy dev qua tao_ban_cap_nhat.bat).

- Lấy các file đã đổi trong git từ bản phát hành trước (tag release-*) tới HEAD.
  Chưa có tag nào, hoặc chạy với --full -> đóng gói toàn bộ code.
- Gói là thư mục CapNhat_MauBieu_<phiên bản>/ (cap_nhat.bat, khoi_phuc.bat, apply_update.py,
  manifest.json, files.zip). Không cần giải nén trên máy LAN -> tránh lỗi tên file tiếng Việt.
- Tự tìm USB đang cắm để ghi gói; không có USB -> lưu vào ban_cap_nhat/.
- Đóng gói xong mới gắn tag release-<phiên bản> vào HEAD.
- --lai <phiên bản>: tạo LẠI gói của một bản đã phát hành (bị mất / ghi nhầm USB) — lấy đúng
  các file đổi từ bản liền trước tới tag release-<phiên bản>, không tạo tag mới.
- Mô hình AI chính tả (models/vn_spell, ~420MB, không nằm trong git): tự kèm vào thư mục mo_hinh/
  của gói khi khác lần đóng gói trước (có hỏi); --kem-mo-hinh để luôn kèm (cài máy LAN mới).
"""
import ctypes
import hashlib
import io
import json
import shutil
import string
import subprocess
import sys
import tarfile
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RELEASE_DIR = Path(__file__).resolve().parent
LOCAL_OUT = ROOT / 'ban_cap_nhat'
USB_FOLDER = 'CapNhat_MauBieu'
KEEP_LOCAL = 3

# Không bao giờ đưa vào gói (dữ liệu riêng của từng máy)
EXCLUDE_PREFIXES = ('db.sqlite3', 'media/', 'private_media/', 'staticfiles/', 'venv/',
                    '.env', 'samples/', 'backups/', 'sao_luu/', 'logs/', 'ban_cap_nhat/', '.claude/', 'VERSION')
PIP_TRIGGERS = ('requirements.txt', 'packages/')
# Ghi chú cập nhật: mục "## Bản tiếp theo" được đổi thành phiên bản + ngày khi đóng gói
GHI_CHU = 'docs/GHI_CHU_CAP_NHAT.md'
BAN_TIEP_THEO = '## Bản tiếp theo'
# Mô hình AI chính tả: chép qua gói (không qua git). Mã băm lần đóng gói gần nhất lưu ở máy dev.
MO_HINH_REL = 'models/vn_spell'
MO_HINH_FILES = ('encoder_model_quantized.onnx', 'decoder_model_quantized.onnx',
                 'decoder_with_past_model_quantized.onnx', 'spiece.model')
MO_HINH_DA_GOI = LOCAL_OUT / '.mo_hinh_da_dong_goi.json'


def git(*args, binary=False):
    out = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, check=True).stdout
    return out if binary else out.decode('utf-8')


def ask(prompt, default='n'):
    ans = input(prompt).strip().lower()
    return (ans or default) == 'y'


def is_excluded(path):
    return path.startswith(EXCLUDE_PREFIXES) or '.bak' in path.rsplit('/', 1)[-1]


def last_release_tag():
    try:
        return git('describe', '--tags', '--abbrev=0', '--match', 'release-*', 'HEAD').strip()
    except subprocess.CalledProcessError:
        return None


def next_version():
    base = datetime.now().strftime('%Y.%m.%d')
    existing = set(git('tag', '--list', f'release-{base}*').split())
    version, n = base, 1
    while f'release-{version}' in existing:
        n += 1
        version = f'{base}.{n}'
    return version


def collect_changes(tag, full, ref='HEAD'):
    if full:
        files = [p for p in git('ls-tree', '-r', '-z', '--name-only', ref).split('\0') if p]
        return files, []
    parts = [p for p in git('diff', '--name-status', '-z', '--no-renames', tag, ref).split('\0') if p]
    changed, deleted = [], []
    for status, path in zip(parts[0::2], parts[1::2]):
        (deleted if status == 'D' else changed).append(path)
    return changed, deleted


def removable_drives():
    """Các ổ USB đang cắm: [(gốc ổ, tên ổ, dung lượng trống)]."""
    k32 = ctypes.windll.kernel32
    drives = []
    mask = k32.GetLogicalDrives()
    for i, letter in enumerate(string.ascii_uppercase):
        if not mask & (1 << i) or letter in 'AB':
            continue
        root = f'{letter}:\\'
        if k32.GetDriveTypeW(root) != 2:  # DRIVE_REMOVABLE
            continue
        label = ctypes.create_unicode_buffer(261)
        if not k32.GetVolumeInformationW(root, label, 261, None, None, None, None, 0):
            continue  # khe thẻ nhớ trống
        drives.append((root, label.value or 'USB', shutil.disk_usage(root).free))
    return drives


def choose_destination():
    drives = removable_drives()
    if len(drives) == 1:
        root, label, _ = drives[0]
        print(f'Tìm thấy USB: {label} ({root})')
        return Path(root) / USB_FOLDER
    if len(drives) > 1:
        print('Có nhiều USB đang cắm:')
        for i, (root, label, free) in enumerate(drives, 1):
            print(f'  {i}. {label} ({root}) - trống {free / 2**30:.1f} GB')
        print('  0. Không dùng USB, lưu vào thư mục ban_cap_nhat')
        while True:
            choice = input('Chọn số: ').strip()
            if choice == '0':
                return LOCAL_OUT
            if choice.isdigit() and 1 <= int(choice) <= len(drives):
                return Path(drives[int(choice) - 1][0]) / USB_FOLDER
    # Không thấy USB: hỏi lại thay vì lặng lẽ lưu vào máy (USB vừa rút / đang nhận lại thì dễ bỏ sót)
    print('*** KHÔNG TÌM THẤY USB NÀO ***')
    try:
        while True:
            chon = input('Cắm USB rồi nhấn Enter để tìm lại, hoặc gõ 0 rồi Enter để lưu vào thư mục ban_cap_nhat: ').strip()
            if chon == '0':
                break
            if removable_drives():
                return choose_destination()
            print('Vẫn chưa thấy USB.')
    except EOFError:   # chạy không có bàn phím (tự động) -> lưu vào máy
        pass
    print('-> Lưu vào thư mục ban_cap_nhat của dự án (nhớ chép sang USB).')
    return LOCAL_OUT


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def mo_hinh_hien_tai():
    """{tên file: sha256} của mô hình trên máy dev, hoặc None nếu thiếu file."""
    d = ROOT / MO_HINH_REL
    if not all((d / f).is_file() for f in MO_HINH_FILES):
        return None
    return {f: sha256(d / f) for f in MO_HINH_FILES}


def mo_hinh_da_goi():
    try:
        return json.loads(MO_HINH_DA_GOI.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def ghi_nho_mo_hinh(files):
    MO_HINH_DA_GOI.parent.mkdir(parents=True, exist_ok=True)
    MO_HINH_DA_GOI.write_text(json.dumps(files, indent=2), encoding='utf-8')


def chon_mo_hinh(bat_buoc, mac_dinh_kem=True):
    """→ {tên file: sha256} nếu kèm mô hình vào gói, None nếu không."""
    files = mo_hinh_hien_tai()
    if files is None:
        if bat_buoc:
            print(f'CẢNH BÁO: không thấy mô hình AI ở {MO_HINH_REL} — gói sẽ không kèm mô hình.')
        return None
    co = sum((ROOT / MO_HINH_REL / f).stat().st_size for f in files) / 2**20
    if bat_buoc:
        print(f'Kèm mô hình AI chính tả ({co:.0f} MB) theo tham số --kem-mo-hinh.')
        return files
    if files == mo_hinh_da_goi():
        return None  # máy LAN đã nhận mô hình này ở gói trước
    print(f'\nMô hình AI chính tả ({MO_HINH_REL}, {co:.0f} MB) mới hoặc đã thay đổi so với lần đóng gói trước.')
    if mac_dinh_kem:
        return files if ask('Kèm mô hình vào gói? [Y/n]: ', default='y') else None
    return files if ask('Kèm mô hình vào gói? [y/N]: ') else None


def dat_phien_ban_ghi_chu(text, version):
    return text.replace(BAN_TIEP_THEO, f'## {version} — {datetime.now():%d/%m/%Y}', 1)


def build_payload(version, base_version, full, changed, deleted, ref='HEAD'):
    pip_install = any(p.startswith(PIP_TRIGGERS) for p in changed + deleted)
    manifest = {
        'version': version,
        'base': base_version,
        'full': full,
        'commit': git('rev-parse', '--short', ref).strip(),
        'created': datetime.now().isoformat(timespec='seconds'),
        'changed': changed,
        'deleted': deleted,
        'pip_install': pip_install,
    }

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        wanted = set(changed)
        if wanted:
            tar_bytes = git('archive', '--format=tar', ref, binary=True)
            with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as tf:
                for member in tf:
                    if member.isfile() and member.name in wanted:
                        content = tf.extractfile(member).read()
                        if member.name == GHI_CHU:
                            content = dat_phien_ban_ghi_chu(content.decode('utf-8'), version).encode('utf-8')
                        zf.writestr(member.name, content)
                        wanted.discard(member.name)
        if wanted:
            raise RuntimeError(f'Không lấy được {len(wanted)} file từ git: {sorted(wanted)[:5]}')
    return manifest, buf.getvalue()


def dung_luong_mo_hinh(manifest):
    mh = manifest.get('mo_hinh')
    return sum((ROOT / mh['thu_muc'] / f).stat().st_size for f in mh['files']) if mh else 0


def ghi_goi(dest, version, manifest, data):
    """Ghi thư mục gói vào dest (ghi vào .dang_tao rồi đổi tên — không để lại gói dở). → đường dẫn gói."""
    target = dest / f'CapNhat_MauBieu_{version}'
    tmp = dest / f'{target.name}.dang_tao'
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    (tmp / 'files.zip').write_bytes(data)
    mh = manifest.get('mo_hinh')
    if mh:  # file ONNX nén không nhỏ đi → chép thẳng, không cho vào zip
        (tmp / 'mo_hinh').mkdir()
        for f in mh['files']:
            print(f'  Chép mô hình: {f}...')
            shutil.copyfile(ROOT / mh['thu_muc'] / f, tmp / 'mo_hinh' / f)
    (tmp / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    for name in ('apply_update.py', 'cap_nhat.bat', 'khoi_phuc.bat'):
        shutil.copy2(RELEASE_DIR / name, tmp / name)
    shutil.rmtree(target, ignore_errors=True)
    tmp.rename(target)
    return target


def release_versions():
    """Các phiên bản đã phát hành, cũ → mới."""
    return [t[8:] for t in git('tag', '--list', 'release-*', '--sort=version:refname').split()]


def tao_lai(version, kem_mo_hinh=False):
    """Tạo lại gói của bản đã phát hành `version` (không tạo tag, không sửa ghi chú trên máy dev)."""
    versions = release_versions()
    if not version:
        print('Các bản đã phát hành gần nhất:', ', '.join(versions[-10:]))
        while True:
            version = input('Nhập phiên bản cần tạo lại (vd 2026.11.26), bỏ trống để thoát: ').strip()
            if not version:
                return 0
            if version in versions:
                break
            print(f'Không có bản {version} — nhập lại theo danh sách trên.')
    if version not in versions:
        print(f'\nLỖI: không có bản {version} (tag release-{version}).')
        return 1
    ref = git('rev-parse', f'release-{version}^{{commit}}').strip()  # commit của bản (không phải object tag)
    i = versions.index(version)
    base_version = versions[i - 1] if i else None
    full = base_version is None
    changed, deleted = collect_changes(f'release-{base_version}' if base_version else None, full, ref)
    changed = [p for p in changed if not is_excluded(p)]
    deleted = [p for p in deleted if not is_excluded(p)]
    print(f'\nTạo lại bản : {version}  (commit {git("rev-parse", "--short", ref).strip()})')
    print(f'Dựa trên bản: {base_version or "(không - gói đầy đủ)"}')
    print(f'File thêm/sửa: {len(changed)}   File xóa: {len(deleted)}')
    manifest, data = build_payload(version, base_version, full, changed, deleted, ref)
    if manifest['pip_install']:
        print('Có thay đổi thư viện -> máy LAN sẽ tự cài lại từ packages/.')
    mh = chon_mo_hinh(kem_mo_hinh, mac_dinh_kem=False)
    if mh:
        manifest['mo_hinh'] = {'thu_muc': MO_HINH_REL, 'files': mh}
    can = len(data) + dung_luong_mo_hinh(manifest)
    dest = choose_destination()
    dest.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(dest).free < can + 1_000_000:
        print(f'\nLỖI: {dest} không đủ chỗ trống (cần {can / 2**20:.1f} MB).')
        return 1
    target = ghi_goi(dest, version, manifest, data)
    if mh:
        ghi_nho_mo_hinh(mh)
    print('\n' + '=' * 60)
    print(f' ĐÃ TẠO LẠI GÓI: {target}')
    print(f' Dung lượng    : {can / 2**20:.1f} MB{"  (có kèm mô hình AI)" if mh else ""}')
    print('=' * 60)
    print(f'Trên máy LAN (đang ở bản {base_version}): chép thư mục này vào máy -> tắt server -> chạy cap_nhat.bat')
    return 0


def chon_chuc_nang():
    """Menu khi mở tao_ban_cap_nhat.bat không kèm tham số → danh sách tham số tương ứng (None = thoát)."""
    print('=' * 60)
    print(' TẠO GÓI CẬP NHẬT MauBieu7202')
    print('=' * 60)
    print('  1. Tạo bản cập nhật MỚI NHẤT (các thay đổi từ bản trước)')
    print('  2. Tạo LẠI bản đã phát hành trước đó (bị mất / ghi nhầm USB)')
    print('  0. Thoát')
    while True:
        chon = input('Chọn chức năng (1 / 2 / 0): ').strip()
        if chon == '1':
            return []
        if chon == '2':
            return ['--lai']
        if chon == '0':
            return None
        print('Chỉ nhập 1, 2 hoặc 0.')


def main():
    args = sys.argv[1:]
    if not args:
        args = chon_chuc_nang()
        if args is None:
            return 0
        print()
    if '--lai' in args:
        i = args.index('--lai')
        print('=' * 60)
        print(' TẠO LẠI GÓI CẬP NHẬT ĐÃ PHÁT HÀNH')
        print('=' * 60)
        lai = args[i + 1] if i + 1 < len(args) and not args[i + 1].startswith('--') else ''
        return tao_lai(lai, '--kem-mo-hinh' in args)
    full = '--full' in args
    print('=' * 60)
    print(' TẠO GÓI CẬP NHẬT MauBieu7202')
    print('=' * 60)

    dirty = [l for l in git('status', '--porcelain').splitlines() if l.strip()]
    if dirty:
        print(f'\nCẢNH BÁO: còn {len(dirty)} file chưa commit. Gói chỉ lấy theo commit mới nhất,')
        print('các thay đổi chưa commit sẽ KHÔNG có trong gói:')
        for line in dirty[:15]:
            print('   ', line)
        if len(dirty) > 15:
            print(f'    ... và {len(dirty) - 15} file khác')
        if not ask('Vẫn tạo gói? [y/N]: '):
            return 1

    tag = last_release_tag()
    if tag is None and not full:
        print('\nChưa có bản phát hành nào -> đóng gói TOÀN BỘ code (lần đầu).')
        full = True
    if tag and not full and git('rev-parse', tag + '^{commit}') == git('rev-parse', 'HEAD'):
        print(f'\nKhông có commit mới kể từ bản {tag[8:]}. Không cần tạo gói.')
        return 0

    base_version = tag[8:] if tag else None
    version = next_version()
    changed, deleted = collect_changes(tag, full)
    changed = [p for p in changed if not is_excluded(p)]
    deleted = [p for p in deleted if not is_excluded(p)]
    if not changed and not deleted:
        print('\nCác commit mới không có file nào cần cập nhật.')
        return 0

    print(f'\nPhiên bản mới : {version}')
    print(f'Dựa trên bản  : {base_version or "(không - gói đầy đủ)"}{"  [gói đầy đủ]" if full and base_version else ""}')
    print(f'File thêm/sửa : {len(changed)}')
    print(f'File xóa      : {len(deleted)}')

    if GHI_CHU not in changed or BAN_TIEP_THEO not in git('show', f'HEAD:{GHI_CHU}'):
        print(f'CẢNH BÁO: chưa có mục "{BAN_TIEP_THEO}" trong {GHI_CHU} -> bản này sẽ không có ghi chú cập nhật.')
        if not ask('Vẫn tạo gói? [y/N]: '):
            return 1

    manifest, data = build_payload(version, base_version, full, changed, deleted)
    if manifest['pip_install']:
        print('Có thay đổi thư viện -> máy LAN sẽ tự cài lại từ packages/.')
    mh = chon_mo_hinh('--kem-mo-hinh' in args)
    if mh:
        manifest['mo_hinh'] = {'thu_muc': MO_HINH_REL, 'files': mh}
    can = len(data) + dung_luong_mo_hinh(manifest)

    dest = choose_destination()
    dest.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(dest).free < can + 1_000_000:
        print(f'\nLỖI: {dest} không đủ chỗ trống (cần {can / 2**20:.1f} MB).')
        return 1
    target = ghi_goi(dest, version, manifest, data)
    if mh:
        ghi_nho_mo_hinh(mh)

    git('tag', '-a', f'release-{version}', '-m', f'Gói cập nhật LAN {version}')

    # Ghi phiên bản vào file ghi chú trên máy dev (giống bản trong gói); commit cùng lần sửa sau
    ghi_chu = ROOT / GHI_CHU
    text = ghi_chu.read_bytes().decode('utf-8') if ghi_chu.exists() else ''
    if BAN_TIEP_THEO in text:
        ghi_chu.write_bytes(dat_phien_ban_ghi_chu(text, version).encode('utf-8'))
        print(f'Đã ghi phiên bản {version} vào {GHI_CHU} - nhớ commit file này.')

    if dest == LOCAL_OUT:
        old = sorted(LOCAL_OUT.glob('CapNhat_MauBieu_*'), key=lambda p: p.stat().st_mtime)
        for p in old[:-KEEP_LOCAL]:
            shutil.rmtree(p, ignore_errors=True)

    print('\n' + '=' * 60)
    print(f' ĐÃ TẠO GÓI: {target}')
    print(f' Dung lượng : {can / 2**20:.1f} MB{"  (có kèm mô hình AI)" if mh else ""}')
    print('=' * 60)
    print('Trên máy LAN: chép thư mục này từ USB vào máy -> tắt server -> chạy cap_nhat.bat')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as e:
        print('LỖI git:', (e.stderr or b'').decode('utf-8', 'replace'))
        sys.exit(1)
