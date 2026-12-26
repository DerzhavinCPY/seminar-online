from django import forms


class ReviewForm(forms.Form):
    text = forms.CharField(label="Текст отзыва", max_length=4000, strip=True, widget=forms.Textarea)
