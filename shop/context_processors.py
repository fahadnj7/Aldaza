from django.conf import settings


def cart(request):
    # bag count and contact links for the navbar and footer
    return {
        "cart_count": sum(request.session.get("cart", {}).values()),
        "whatsapp": settings.ALDAZA_WHATSAPP,
        "instagram": settings.ALDAZA_INSTAGRAM,
    }
