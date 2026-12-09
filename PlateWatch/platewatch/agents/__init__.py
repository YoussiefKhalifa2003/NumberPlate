"""One agent per website."""

from .autotraders import AutotradersAgent
from .buyanycar import BuyAnyCarAgent
from .licenseplate import LicensePlateAgent
from .luxuryplates import LuxuryPlatesAgent
from .xplate import XplateAgent

AGENTS = {
    "licenseplate": LicensePlateAgent,
    "xplate": XplateAgent,
    "buyanycar": BuyAnyCarAgent,
    "autotraders": AutotradersAgent,
    "luxuryplates": LuxuryPlatesAgent,
}
