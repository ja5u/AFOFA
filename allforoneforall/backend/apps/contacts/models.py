from django.db import models


class VendorContact(models.Model):
    product = models.OneToOneField("app_catalog.Product", primary_key=True, on_delete=models.CASCADE)
    url = models.URLField(max_length=2048)
    confirmed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "product_contacts"
