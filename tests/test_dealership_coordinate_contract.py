import pytest
from pydantic import ValidationError

from src.api.v1.models.dealership_models import DealershipCreateRequest, DealershipUpdateRequest
from src.infrastructure.catalog.schema import DealershipItem

BASE = {'name': 'Dealer', 'address': 'Address', 'city_id': 1}

def test_create_requires_coordinates_and_accepts_zero():
    with pytest.raises(ValidationError):
        DealershipCreateRequest(**BASE)
    assert DealershipCreateRequest(**BASE, latitude=0, longitude=0).latitude == 0
    with pytest.raises(ValidationError):
        DealershipCreateRequest(**BASE, latitude=91, longitude=0)

def test_patch_preserves_omitted_coordinates_and_rejects_null_or_invalid():
    assert DealershipUpdateRequest(name='Dealer').latitude is None
    for data in ({'latitude': None}, {'longitude': 181}):
        with pytest.raises(ValidationError):
            DealershipUpdateRequest(**data)

def test_catalog_requires_coordinates():
    with pytest.raises(ValidationError):
        DealershipItem(name='Dealer', city='City', country='Country', address='Address')
