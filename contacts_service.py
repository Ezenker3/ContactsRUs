import base64
from dataclasses import dataclass
from typing import List, Optional

PERSON_FIELDS = "names,photos,organizations"


@dataclass
class Contact:
    resource_name: str
    display_name: str
    has_photo: bool
    photo_url: Optional[str]
    organization: Optional[str]


def _extract_contact(person: dict) -> Optional[Contact]:
    names = person.get("names") or []
    if not names:
        return None
    display_name = names[0].get("displayName", "").strip()
    if not display_name:
        return None

    photos = person.get("photos") or []
    photo_url = None
    has_photo = False
    for photo in photos:
        if not photo.get("default"):
            photo_url = photo.get("url")
            has_photo = True
            break
    if photo_url is None and photos:
        photo_url = photos[0].get("url")

    organizations = person.get("organizations") or []
    organization = organizations[0].get("name") if organizations else None

    return Contact(
        resource_name=person["resourceName"],
        display_name=display_name,
        has_photo=has_photo,
        photo_url=photo_url,
        organization=organization,
    )


def list_contacts(service) -> List[Contact]:
    contacts = []
    page_token = None
    while True:
        response = (
            service.people()
            .connections()
            .list(
                resourceName="people/me",
                pageSize=1000,
                personFields=PERSON_FIELDS,
                pageToken=page_token,
            )
            .execute()
        )
        for person in response.get("connections", []):
            contact = _extract_contact(person)
            if contact:
                contacts.append(contact)
        page_token = response.get("nextPageToken")
        if not page_token:
            break

    contacts.sort(key=lambda c: c.display_name.lower())
    return contacts


def update_contact_photo(service, resource_name: str, image_bytes: bytes) -> Contact:
    encoded = base64.b64encode(image_bytes).decode("utf-8")
    response = (
        service.people()
        .updateContactPhoto(
            resourceName=resource_name,
            body={"photoBytes": encoded, "personFields": PERSON_FIELDS},
        )
        .execute()
    )
    person = response.get("person")
    if person:
        contact = _extract_contact(person)
        if contact:
            return contact
    raise RuntimeError("Photo update succeeded but the server did not return updated contact data.")
