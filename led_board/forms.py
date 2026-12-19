from io import BytesIO
from pathlib import Path

from django import forms
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.core.validators import FileExtensionValidator
from PIL import Image, ImageOps

from savings_calculator.models import InterestRate

from .models import RATE_FIELDS, BoardSetting, ExchangeRate, LedSlide

MAX_IMAGE_BYTES = 30 * 1024 * 1024
KEEP_IMAGE_BYTES = 10 * 1024 * 1024  # ảnh lớn hơn mức này được thu nhỏ trước khi lưu
KEEP_EXTENSIONS = ('jpg', 'jpeg', 'png', 'webp')
CONVERT_EXTENSIONS = ('jfif', 'bmp', 'gif')
MAX_IMAGE_SIDE = 1920
COLOR_FIELDS = (
    'color_background', 'color_header', 'color_header_text', 'color_text', 'color_label',
)
SIZE_FIELDS = ('fit', 'width_percent', 'height_percent')
SIZE_WIDGETS = {
    'fit': forms.Select(attrs={'class': 'form-select form-select-sm'}),
    'width_percent': forms.NumberInput(attrs={'class': 'form-control form-control-sm'}),
    'height_percent': forms.NumberInput(attrs={'class': 'form-control form-control-sm'}),
}


class ExchangeRateForm(forms.ModelForm):
    class Meta:
        model = ExchangeRate
        fields = ('code', *RATE_FIELDS, 'order')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in RATE_FIELDS:
            self.fields[name].required = True
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control form-control-sm'

    def clean_code(self):
        return self.cleaned_data['code'].strip().upper()

    def clean(self):
        data = super().clean()
        sell = data.get('sell_transfer')
        if sell and any(data.get(buy) and data[buy] > sell for buy in ('buy_cash', 'buy_transfer')):
            self.add_error('sell_transfer', 'Giá bán phải lớn hơn hoặc bằng giá mua.')
        return data


class SavingsProductPickForm(forms.ModelForm):
    class Meta:
        model = BoardSetting
        fields = ('savings_product',)
        widgets = {
            'savings_product': forms.Select(attrs={
                'class': 'form-select', 'onchange': 'this.form.submit()',
            }),
        }


class SavingsRateForm(forms.ModelForm):
    class Meta:
        model = InterestRate
        fields = (
            'term_month_min', 'term_month_max', 'description',
            'interest_rate_yearly', 'effective_date', 'is_active',
        )
        widgets = {
            'effective_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name != 'is_active':
                field.widget.attrs['class'] = 'form-control form-control-sm'

    def clean_interest_rate_yearly(self):
        value = self.cleaned_data['interest_rate_yearly']
        if not 0 < value <= 100:
            raise forms.ValidationError('Lãi suất phải lớn hơn 0 và không quá 100.')
        return value

    def clean(self):
        data = super().clean()
        low, high = data.get('term_month_min'), data.get('term_month_max')
        if low is not None and high is not None and high < low:
            self.add_error('term_month_max', 'Kỳ hạn đến phải lớn hơn hoặc bằng kỳ hạn từ.')
        return data


class BoardSettingForm(forms.ModelForm):
    class Meta:
        model = BoardSetting
        fields = (
            'rate_seconds', 'savings_seconds', 'slide_seconds',
            'board_width', 'board_height', 'remind_time', 'shutdown_time', 'ticker_text',
        )
        widgets = {
            'remind_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
            'shutdown_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'


def _convert_image(upload):
    """Thu nhỏ và đổi sang JPG (PNG nếu ảnh có thể trong suốt); ảnh GIF chỉ lấy khung đầu."""
    upload.seek(0)
    with Image.open(upload) as source:
        image = ImageOps.exif_transpose(source)
        keep_alpha = image.mode in ('P', 'PA', 'LA', 'RGBA')
        image = image.convert('RGBA' if keep_alpha else 'RGB')
    image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    out = BytesIO()
    image.save(out, 'PNG' if keep_alpha else 'JPEG', quality=92)
    name = Path(upload.name).stem + ('.png' if keep_alpha else '.jpg')
    return ContentFile(out.getvalue(), name=name)


class MultipleFileInput(forms.FileInput):
    allow_multiple_selected = True


def _image_field(widget, **kwargs):
    return forms.ImageField(
        widget=widget,
        validators=[FileExtensionValidator(
            KEEP_EXTENSIONS + CONVERT_EXTENSIONS,
            message='Không nhận ảnh đuôi .%(extension)s. Dùng JPG, PNG, WEBP, JFIF, BMP hoặc GIF.',
        )],
        error_messages={
            'invalid_image': 'Không đọc được ảnh này (file hỏng hoặc là ảnh HEIC của iPhone). Đổi sang JPG rồi thử lại.',
        },
        **kwargs,
    )


def _prepare_image(image):
    if image.size > MAX_IMAGE_BYTES:
        raise forms.ValidationError('Ảnh không được lớn hơn 30 MB.')
    extension = Path(image.name).suffix[1:].lower()
    if extension in CONVERT_EXTENSIONS or image.size > KEEP_IMAGE_BYTES:
        return _convert_image(image)
    return image


class SlideSizeMixin:
    """Cách hiện và kích thước ảnh; để trống thì giữ giá trị đang có."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in SIZE_FIELDS:
            self.fields[name].required = False

    def size_fields(self):
        return [self['width_percent'], self['height_percent']]

    def clean_fit(self):
        return self.cleaned_data['fit'] or self.instance.fit

    def clean_width_percent(self):
        return self.cleaned_data['width_percent'] or self.instance.width_percent

    def clean_height_percent(self):
        return self.cleaned_data['height_percent'] or self.instance.height_percent


class SlideUploadForm(SlideSizeMixin, forms.ModelForm):
    """Kiểm tra từng ảnh một; trang tải lên gọi form này cho mỗi file đã chọn."""
    image = _image_field(MultipleFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}))

    class Meta:
        model = LedSlide
        fields = ('image', *SIZE_FIELDS)
        widgets = SIZE_WIDGETS

    def clean_image(self):
        return _prepare_image(self.cleaned_data['image'])


class AppearanceForm(forms.ModelForm):
    logo = _image_field(
        forms.ClearableFileInput(), required=False,
        label=BoardSetting._meta.get_field('logo').verbose_name,
    )

    class Meta:
        model = BoardSetting
        fields = ('branch_name', 'logo', *COLOR_FIELDS, 'font_percent')
        widgets = {name: forms.TextInput(attrs={'type': 'color'}) for name in COLOR_FIELDS}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name == 'logo':
                continue
            color = ' form-control-color' if name in COLOR_FIELDS else ''
            field.widget.attrs['class'] = 'form-control' + color
            field.widget.attrs['data-default'] = BoardSetting._meta.get_field(name).default

    def clean_logo(self):
        logo = self.cleaned_data['logo']
        # Không chọn file mới thì giữ logo cũ, hoặc False khi tích xóa logo.
        return _prepare_image(logo) if isinstance(logo, UploadedFile) else logo


class SlideEditForm(SlideSizeMixin, forms.ModelForm):
    class Meta:
        model = LedSlide
        fields = ('order', *SIZE_FIELDS, 'seconds', 'start_date', 'end_date', 'is_active')
        widgets = {
            **SIZE_WIDGETS,
            'order': forms.NumberInput(attrs={'class': 'form-control form-control-sm'}),
            'seconds': forms.NumberInput(attrs={'class': 'form-control form-control-sm'}),
            'start_date': forms.DateInput(
                format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control form-control-sm'},
            ),
            'end_date': forms.DateInput(
                format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control form-control-sm'},
            ),
        }

    def clean(self):
        data = super().clean()
        start, end = data.get('start_date'), data.get('end_date')
        if start and end and end < start:
            self.add_error('end_date', 'Ngày kết thúc phải sau ngày bắt đầu.')
        return data
