import arabic_reshaper
import hashlib
import json
import math
import os
import random
import re
import requests
import sys
import threading
import time
import urllib.parse
import urllib3
import webbrowser
from bidi.algorithm import get_display
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from PIL import Image, ImageDraw, ImageFont


# ======================= 1. ENVIRONNEMENT, JOURNAUX & PONTS MATÉRIELS ANDROID ==========================

DEBUG = False
if DEBUG:
    os.environ['KIVY_LOG_LEVEL'] = 'info'
    os.environ['KIVY_NO_CONSOLELOG'] = '0'
else:
    os.environ['KIVY_LOG_LEVEL'] = 'error'
    os.environ['KIVY_NO_CONSOLELOG'] = '1'

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from kivy.animation import Animation
from kivy.clock import Clock, mainthread
from kivy.config import Config
from kivy.core.clipboard import Clipboard
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.graphics.context_instructions import PopMatrix, PushMatrix, Rotate
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.network.urlrequest import UrlRequest as OriginalUrlRequest
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    ListProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.storage.jsonstore import JsonStore
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.camera import Camera
from kivy.uix.modalview import ModalView
from kivy.uix.recycleview import RecycleView
from kivy.uix.recycleview.views import RecycleDataViewBehavior
from kivy.utils import platform
from kivymd import fonts_path
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import (
    MDFillRoundFlatButton,
    MDFillRoundFlatIconButton,
    MDFlatButton,
    MDIconButton,
    MDRaisedButton,
)
from kivymd.uix.card import MDCard, MDSeparator
from kivymd.uix.dialog import MDDialog
from kivymd.uix.fitimage import FitImage
from kivymd.uix.floatlayout import MDFloatLayout
from kivymd.uix.gridlayout import MDGridLayout
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.list import MDList
from kivymd.uix.pickers import MDDatePicker
from kivymd.uix.progressbar import MDProgressBar
from kivymd.uix.screen import MDScreen
from kivymd.uix.screenmanager import MDScreenManager
from kivymd.uix.scrollview import MDScrollView
from kivymd.uix.selectioncontrol import MDCheckbox
from kivymd.uix.spinner import MDSpinner
from kivymd.uix.textfield import MDTextField

if DEBUG:
    Config.set('kivy', 'log_level', 'info')
    Config.set('kivy', 'log_enable', 1)
else:
    Config.set('kivy', 'log_level', 'error')
    Config.set('kivy', 'log_enable', 0)
Config.write()

try:
    from pyzbar.pyzbar import decode as zbar_decode
except ImportError:
    zbar_decode = None

NativeLocationListener = None
PythonActivity = None
Context = None
LocationManager = None
BluetoothAdapter = None
UUID = None
ToneGenerator = None

if platform == 'android':
    try:
        from jnius import PythonJavaClass, autoclass, java_method
        from android.permissions import Permission, request_permissions

        Context = autoclass('android.content.Context')
        LocationManager = autoclass('android.location.LocationManager')
        PythonActivity = autoclass('org.kivy.android.PythonActivity')
        BluetoothAdapter = autoclass('android.bluetooth.BluetoothAdapter')
        UUID = autoclass('java.util.UUID')
        ToneGenerator = autoclass('android.media.ToneGenerator')

        class NativeLocationListener(PythonJavaClass):
            __javainterfaces__ = ['android/location/LocationListener']

            def __init__(self, callback):
                super().__init__()
                self.callback = callback

            @java_method('(Ljava/util/List;)V')
            @java_method('(Landroid/location/Location;)V')
            def onLocationChanged(self, args):
                try:
                    is_list = False
                    try:
                        if args and hasattr(args, 'size') and args.size() >= 0:
                            is_list = True
                    except Exception:
                        is_list = False
                    if is_list:
                        if args.size() > 0:
                            self.callback(args.get(args.size() - 1))
                    else:
                        self.callback(args)
                except Exception as exc:
                    if DEBUG:
                        print(f'[GPS] Location parse error: {exc}')

            @java_method('(Ljava/lang/String;)V')
            def onProviderEnabled(self, provider):
                pass

            @java_method('(Ljava/lang/String;)V')
            def onProviderDisabled(self, provider):
                pass

            @java_method('(Ljava/lang/String;ILandroid/os/Bundle;)V')
            def onStatusChanged(self, provider, status, extras):
                pass
    except Exception as exc:
        if DEBUG:
            print(f'[ANDROID INIT] Optional JNI bridge error: {exc}')

APP_DIR = os.path.dirname(os.path.abspath(__file__))
FONT_FILE = os.path.join(APP_DIR, 'font.ttf')
_custom_font_loaded = False
try:
    if os.path.exists(FONT_FILE) and os.path.isfile(FONT_FILE):
        for _fname in ('ArabicFont', 'Roboto', 'RobotoMedium', 'RobotoBold'):
            LabelBase.register(name=_fname, fn_regular=FONT_FILE, fn_bold=FONT_FILE)
        _custom_font_loaded = True
except Exception:
    _custom_font_loaded = False

if not _custom_font_loaded:
    _fb_reg = os.path.join(fonts_path, 'Roboto-Regular.ttf')
    _fb_bold = os.path.join(fonts_path, 'Roboto-Bold.ttf')
    try:
        LabelBase.register(name='ArabicFont', fn_regular=_fb_reg, fn_bold=_fb_bold)
    except Exception:
        LabelBase.register(name='ArabicFont', fn_regular=None, fn_bold=None)

_DEFAULT_RESHAPER = arabic_reshaper.ArabicReshaper(
    configuration={
        'delete_harakat': True,
        'support_ligatures': True,
        'use_unshaped_instead_of_isolated': True,
    }
)
_INPUT_RESHAPER = arabic_reshaper.ArabicReshaper(
    configuration={
        'delete_harakat': True,
        'support_ligatures': False,
        'use_unshaped_instead_of_isolated': True,
    }
)
_AR_ANTI_LIGATURE = '\u200c'
_AR_LAM_ALEF_RE = re.compile('([لﻝﻞﻟﻠ])([آأإاٱﭐﭑﺁﺂﺃﺄﺇﺈﺍﺎ])')
_AR_RAW_RE = re.compile('[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff]')


def ar_visual(text, shaper=None) -> str:
    if text is None:
        return ''
    if not isinstance(text, str):
        text = str(text)
    if not text or not _AR_RAW_RE.search(text):
        return text
    try:
        visual = get_display((shaper or _DEFAULT_RESHAPER).reshape(text))
        return _AR_LAM_ALEF_RE.sub(lambda m: m.group(1) + _AR_ANTI_LIGATURE + m.group(2), visual)
    except Exception:
        return text


# ========================= 2. PROTOCOLE SERVEUR & CONSTANTES MÉTIER ==================================

APP_NAME = 'MagPro Vendeur'
APP_VERSION = '8.1.0'
COPYRIGHT_YEAR = '2027'
API_PORT = 5000

UNLIMITED_STOCK_VALUE = -999999999999
UNLIMITED_STOCK_THRESHOLD = -900000000000
MAX_AMOUNT_LIMIT = Decimal('1000000000')
MAX_QTY_LIMIT = Decimal('100000000')
MAX_PERCENT_LIMIT = Decimal('100')

DEFAULT_CUSTOMER_ID = 1
DEFAULT_SUPPLIER_ID = 2
DEFAULT_PRODUCT_ID = 1

DEFAULT_CUSTOMER_ALIASES = (
    'زبون افتراضي',
    'Comptoir',
    'Client',
    'DEFAULT_CUSTOMER',
    'COMPTOIR',
    'Passager',
)
DEFAULT_SUPPLIER_ALIASES = (
    'مورد افتراضي',
    'Fournisseur',
    'DEFAULT_SUPPLIER',
    'FOURNISSEUR',
)
DEFAULT_ENTITY_ALIASES = DEFAULT_CUSTOMER_ALIASES + DEFAULT_SUPPLIER_ALIASES
DEFAULT_PRODUCT_ALIASES = (
    'منتج افتراضي',
    'Default Product',
    'DEFAULT_PRODUCT_NAME',
    'Autre Article',
)

ROLE_ADMIN_ALIASES = ('مدير', 'مسؤول', 'Admin', 'Manager', 'Administrator')
ROLE_CASHIER_ALIASES = ('بائع', 'Cashier', 'vendeur', 'seller', 'baye')

LOC_STORE = 'store'
LOC_WAREHOUSE = 'warehouse'
LOC_TRUCK = 'truck'

FAM_ALL = 'TOUS'

DOC_BV = 'BV'
DOC_BA = 'BA'
DOC_FC = 'FC'
DOC_FF = 'FF'
DOC_FP = 'FP'
DOC_DP = 'DP'
DOC_RC = 'RC'
DOC_RF = 'RF'
DOC_TR = 'TR'
DOC_BI = 'BI'
DOC_BE = 'BE'
DOC_BS = 'BS'
DOC_DS = 'DS'

DOC_LABELS_FR = {
    DOC_BV: 'Bon de Vente',
    DOC_BA: "Bon d'Achat",
    DOC_FC: 'Facture Vente',
    DOC_FF: 'Facture Achat',
    DOC_RC: 'Retour Client',
    DOC_RF: 'Retour Fournisseur',
    DOC_TR: 'Transfert de Stock',
    DOC_FP: 'Facture Proforma',
    DOC_DP: 'Bon de Commande',
    DOC_BI: 'Bon Initial',
    DOC_BE: "Bon d'Entrée",
    DOC_BS: 'Bon de Sortie',
    DOC_DS: 'Demande de Stock',
}

RECEIPT_TITLES_FR = {
    DOC_BV: 'BON DE VENTE',
    DOC_BA: "BON D'ACHAT",
    DOC_FC: 'FACTURE',
    DOC_FF: 'FACTURE ACHAT',
    DOC_RC: 'RETOUR CLIENT',
    DOC_RF: 'RETOUR FOURN.',
    DOC_TR: 'TRANSFERT',
    DOC_FP: 'PROFORMA',
    DOC_DP: 'COMMANDE',
    DOC_BI: 'BON INITIAL',
    DOC_BE: "BON D'ENTRÉE",
    DOC_BS: 'BON DE SORTIE',
}

DOC_VISUALS = {
    DOC_BV: {'name': 'Bon de Vente', 'icon': 'cart', 'color': (0, 0.5, 0.8, 1), 'bg': (0.98, 0.99, 1, 1)},
    DOC_BA: {'name': "Bon d'Achat", 'icon': 'truck', 'color': (0.9, 0.5, 0, 1), 'bg': (1, 0.98, 0.94, 1)},
    DOC_FC: {'name': 'Facture Vente', 'icon': 'file-document', 'color': (0, 0.25, 0.8, 1), 'bg': (0.96, 0.97, 1, 1)},
    DOC_FF: {'name': 'Facture Achat', 'icon': 'file-document-edit', 'color': (0.9, 0.3, 0, 1), 'bg': (1, 0.95, 0.92, 1)},
    DOC_FP: {'name': 'Facture Proforma', 'icon': 'file-document-outline', 'color': (0.5, 0, 0.5, 1), 'bg': (0.98, 0.95, 1, 1)},
    DOC_DP: {'name': 'Bon de Commande', 'icon': 'clipboard-list', 'color': (0, 0.55, 0.55, 1), 'bg': (0.94, 0.99, 0.99, 1)},
    DOC_RC: {'name': 'Retour Client', 'icon': 'keyboard-return', 'color': (0.8, 0, 0, 1), 'bg': (1, 0.95, 0.95, 1)},
    DOC_RF: {'name': 'Retour Fournisseur', 'icon': 'undo', 'color': (0, 0.6, 0.6, 1), 'bg': (0.95, 1, 1, 1)},
    DOC_BE: {'name': "Bon d'Entrée", 'icon': 'tray-arrow-down', 'color': (0, 0.6, 0.2, 1), 'bg': (0.93, 1, 0.94, 1)},
    DOC_BS: {'name': 'Bon de Sortie', 'icon': 'tray-arrow-up', 'color': (0.55, 0.3, 0.1, 1), 'bg': (0.98, 0.95, 0.92, 1)},
    DOC_TR: {'name': 'Transfert Stock', 'icon': 'swap-horizontal', 'color': (0.5, 0, 0.5, 1), 'bg': (0.97, 0.93, 1, 1)},
    DOC_BI: {'name': 'Bon Initial', 'icon': 'database-plus', 'color': (0, 0.5, 0.5, 1), 'bg': (0.95, 0.99, 0.99, 1)},
    DOC_DS: {'name': 'Demande Stock', 'icon': 'truck-delivery', 'color': (0.1, 0.4, 0.8, 1), 'bg': (0.92, 0.96, 1, 1)},
}

EXPENSE_CATEGORIES = (
    'Autre',
    'Assurance',
    'Banque / Frais bancaires',
    'Comptabilité / Juridique',
    'Électricité / Gaz / Eau',
    'Emballage / Sachets',
    'Équipement / Matériel',
    'Fournitures',
    'Frais divers',
    'Impôts / Taxes',
    'Internet / Téléphone',
    'Livraison / Expédition',
    'Loyer',
    'Maintenance',
    'Nettoyage / Hygiène',
    'Publicité / Marketing',
    'Restauration / Café',
    'Salaires / Avances',
    'Sécurité / Gardiennage',
    'Transport / Carburant',
    'Voyage / Déplacement',
)

EXPENSE_CATEGORY_STYLES = {
    'Autre': {'icon': 'cash-minus', 'color': (0.80, 0.14, 0.14, 1), 'bg': (1, 0.93, 0.93, 1)},
    'Assurance': {'icon': 'shield-check-outline', 'color': (0.08, 0.45, 0.82, 1), 'bg': (0.90, 0.95, 1, 1)},
    'Banque / Frais bancaires': {'icon': 'bank-outline', 'color': (0.18, 0.35, 0.68, 1), 'bg': (0.91, 0.94, 1, 1)},
    'Comptabilité / Juridique': {'icon': 'scale-balance', 'color': (0.42, 0.25, 0.68, 1), 'bg': (0.95, 0.92, 1, 1)},
    'Électricité / Gaz / Eau': {'icon': 'lightning-bolt-outline', 'color': (0.88, 0.52, 0.0, 1), 'bg': (1, 0.96, 0.88, 1)},
    'Électricité/Gaz': {'icon': 'lightning-bolt-outline', 'color': (0.88, 0.52, 0.0, 1), 'bg': (1, 0.96, 0.88, 1)},
    'Emballage / Sachets': {'icon': 'package-variant', 'color': (0.62, 0.38, 0.12, 1), 'bg': (0.98, 0.94, 0.89, 1)},
    'Équipement / Matériel': {'icon': 'tools', 'color': (0.28, 0.38, 0.48, 1), 'bg': (0.92, 0.94, 0.97, 1)},
    'Fournitures': {'icon': 'package-variant-closed', 'color': (0.0, 0.55, 0.55, 1), 'bg': (0.90, 0.98, 0.98, 1)},
    'Frais divers': {'icon': 'dots-horizontal-circle-outline', 'color': (0.42, 0.46, 0.54, 1), 'bg': (0.94, 0.95, 0.97, 1)},
    'Impôts / Taxes': {'icon': 'receipt-text-outline', 'color': (0.76, 0.16, 0.26, 1), 'bg': (1, 0.92, 0.93, 1)},
    'Internet / Téléphone': {'icon': 'wifi', 'color': (0.0, 0.48, 0.78, 1), 'bg': (0.90, 0.96, 1, 1)},
    'Livraison / Expédition': {'icon': 'truck-delivery', 'color': (0.85, 0.45, 0.0, 1), 'bg': (1, 0.95, 0.89, 1)},
    'Loyer': {'icon': 'home-city-outline', 'color': (0.35, 0.28, 0.78, 1), 'bg': (0.93, 0.92, 1, 1)},
    'Maintenance': {'icon': 'wrench-outline', 'color': (0.55, 0.32, 0.12, 1), 'bg': (0.98, 0.94, 0.90, 1)},
    'Nettoyage / Hygiène': {'icon': 'broom', 'color': (0.04, 0.58, 0.48, 1), 'bg': (0.90, 0.98, 0.96, 1)},
    'Publicité / Marketing': {'icon': 'bullhorn-outline', 'color': (0.68, 0.15, 0.58, 1), 'bg': (0.99, 0.92, 0.98, 1)},
    'Restauration / Café': {'icon': 'coffee-outline', 'color': (0.52, 0.30, 0.15, 1), 'bg': (0.97, 0.94, 0.91, 1)},
    'Nourriture/Boisson': {'icon': 'coffee-outline', 'color': (0.52, 0.30, 0.15, 1), 'bg': (0.97, 0.94, 0.91, 1)},
    'Salaires / Avances': {'icon': 'account-cash-outline', 'color': (0.04, 0.58, 0.25, 1), 'bg': (0.90, 0.98, 0.92, 1)},
    'Salaires/Avances': {'icon': 'account-cash-outline', 'color': (0.04, 0.58, 0.25, 1), 'bg': (0.90, 0.98, 0.92, 1)},
    'Sécurité / Gardiennage': {'icon': 'shield-lock-outline', 'color': (0.20, 0.30, 0.55, 1), 'bg': (0.91, 0.93, 0.98, 1)},
    'Transport / Carburant': {'icon': 'gas-station-outline', 'color': (0.08, 0.45, 0.82, 1), 'bg': (0.90, 0.95, 1, 1)},
    'Transport': {'icon': 'gas-station-outline', 'color': (0.08, 0.45, 0.82, 1), 'bg': (0.90, 0.95, 1, 1)},
    'Voyage / Déplacement': {'icon': 'car', 'color': (0.0, 0.52, 0.62, 1), 'bg': (0.90, 0.97, 0.99, 1)},
}


def get_expense_style(category: str) -> dict:
    return EXPENSE_CATEGORY_STYLES.get(str(category or '').strip(), EXPENSE_CATEGORY_STYLES['Autre'])


class ServerProtocol:

    PAY_DEFAULT = ''
    PAY_CASH = 'دفع نقدًا'
    PAY_CHECK = 'صك بنكي'
    PAY_WIRE = 'تحويل بنكي'
    PAY_DEPOSIT = 'إيداع'

    CASH_PAYMENT_ALIASES = frozenset({
        PAY_CASH,
        'Espèce',
        'Espèces',
        'Cash',
        'نقد',
        'دفع نقدا',
    })

    PAYMENT_METHODS = (
        {'label': 'Par défaut', 'value': PAY_DEFAULT},
        {'label': 'Espèce', 'value': PAY_CASH},
        {'label': 'Chèque', 'value': PAY_CHECK},
        {'label': 'Virement', 'value': PAY_WIRE},
        {'label': 'Versement', 'value': PAY_DEPOSIT},
    )

    PRICE_CAT_DETAIL = 'تجزئة'
    PRICE_CAT_SEMI = 'نصف جملة'
    PRICE_CAT_GROS = 'جملة'

    PRICE_CATEGORY_FR_TO_SERVER = {
        'Détail': PRICE_CAT_DETAIL,
        'Demi-Gros': PRICE_CAT_SEMI,
        'Gros': PRICE_CAT_GROS,
        PRICE_CAT_DETAIL: PRICE_CAT_DETAIL,
        PRICE_CAT_SEMI: PRICE_CAT_SEMI,
        PRICE_CAT_GROS: PRICE_CAT_GROS,
    }

    PRICE_CATEGORY_SERVER_TO_FR = {
        PRICE_CAT_DETAIL: 'Détail',
        PRICE_CAT_SEMI: 'Demi-Gros',
        PRICE_CAT_GROS: 'Gros',
        'Détail': 'Détail',
        'Demi-Gros': 'Demi-Gros',
        'Gros': 'Gros',
    }

    @classmethod
    def is_cash_payment(cls, method_str: str) -> bool:
        clean = str(method_str or '').strip()
        if clean in cls.CASH_PAYMENT_ALIASES:
            return True
        low = clean.lower()
        return any(tok in low for tok in ('espèce', 'espece', 'cash', 'نقد'))

    @classmethod
    def to_server_price_category(cls, ui_cat: str) -> str:
        return cls.PRICE_CATEGORY_FR_TO_SERVER.get(str(ui_cat or '').strip(), cls.PRICE_CAT_DETAIL)

    @classmethod
    def to_ui_price_category(cls, server_cat: str) -> str:
        return cls.PRICE_CATEGORY_SERVER_TO_FR.get(str(server_cat or '').strip(), 'Détail')

    @classmethod
    def is_seller_role(cls, role: str) -> bool:
        clean = str(role or '').strip()
        if clean in ROLE_ADMIN_ALIASES:
            return False
        return clean in ROLE_CASHIER_ALIASES or clean.lower() in ('cashier', 'baye', 'vendeur', 'seller')

    @classmethod
    def is_default_entity_name(cls, name: str) -> bool:
        return str(name or '').strip() in DEFAULT_ENTITY_ALIASES

    @classmethod
    def is_default_product(cls, product: dict) -> bool:
        if not product:
            return False
        if str(product.get('id', '')) == str(DEFAULT_PRODUCT_ID):
            return True
        p_name = str(product.get('name', '')).strip()
        return p_name in DEFAULT_PRODUCT_ALIASES or p_name.lower().startswith('autre article')

    @classmethod
    def translate_server_error_fr(cls, raw_msg: str) -> str:
        msg = str(raw_msg or '').strip()
        if not msg:
            return 'Erreur inconnue renvoyée par le serveur.'
        low = msg.lower()
        if 'pin' in low and ('invalide' in low or 'denied' in low):
            return 'Accès refusé : Code PIN serveur invalide ou manquant.'
        if 'stock insufficient' in low:
            return msg.replace('Stock insufficient for', 'Stock insuffisant pour').replace(
                'Available:', 'Disponible :'
            ).replace('Required:', 'Demandé :')
        if 'product is used in transactions' in low:
            return "Suppression impossible : ce produit est déjà utilisé dans des opérations."
        if 'product name or code might exist' in low:
            return 'Erreur : ce nom de produit ou ce code existe déjà.'
        if 'barcode already exists' in low:
            return 'Erreur : ce code-barres est déjà attribué à un autre produit.'
        if 'impossible de supprimer' in low or 'impossible de modifier' in low or 'hors limites' in low:
            return msg
        if 'chauffeur introuvable' in low:
            return 'Compte chauffeur introuvable sur le serveur.'
        if 'mot de passe incorrect' in low:
            return "Nom d'utilisateur ou mot de passe incorrect."
        return msg


# ======================= 3. MOTEUR FINANCIER & FISCAL =================================

class FinancialEngine:

    TWO_PLACES = Decimal('0.01')
    FOUR_PLACES = Decimal('0.0001')

    @staticmethod
    def to_decimal(value, default: str = '0.00') -> Decimal:
        if value is None or value == '':
            return Decimal(default)
        if isinstance(value, Decimal):
            return value if value.is_finite() else Decimal(default)
        try:
            d = Decimal(str(value).strip().replace(' ', '').replace(',', '.'))
            return d if d.is_finite() else Decimal(default)
        except (InvalidOperation, ValueError, TypeError):
            return Decimal(default)

    @classmethod
    def quantize_money(cls, value) -> Decimal:
        return cls.to_decimal(value).quantize(cls.TWO_PLACES, rounding=ROUND_HALF_UP)

    @classmethod
    def quantize_qty(cls, value) -> Decimal:
        return cls.to_decimal(value).quantize(cls.FOUR_PLACES, rounding=ROUND_HALF_UP)

    @classmethod
    def format_money(cls, value, with_currency: bool = True) -> str:
        val = cls.quantize_money(value)
        formatted = f'{val:,.2f}'.replace(',', ' ').replace('.', ',')
        return f'{formatted} DA' if with_currency else formatted

    @classmethod
    def format_money_plain(cls, value, with_currency: bool = True) -> str:
        val = cls.quantize_money(value)
        txt = f'{val:.2f}'
        return f'{txt} DA' if with_currency else txt

    @classmethod
    def format_qty(cls, value) -> str:
        d = cls.to_decimal(value)
        if d == d.to_integral_value():
            return str(int(d))
        return f'{d.normalize():f}'

    @classmethod
    def calculate_stamp_duty(cls, net_to_pay) -> Decimal:
        val = cls.to_decimal(net_to_pay)
        if val <= Decimal('300'):
            return Decimal('0.00')
        if val <= Decimal('500000'):
            duty = val * Decimal('0.01')
        elif val <= Decimal('1000000'):
            duty = val * Decimal('0.015')
        else:
            duty = val * Decimal('0.02')
        duty_q = duty.quantize(cls.TWO_PLACES, rounding=ROUND_HALF_UP)
        return max(Decimal('5.00'), duty_q)

    @classmethod
    def calculate_cart_totals(cls, cart_items: list, is_invoice_mode: bool = False) -> tuple:
        total_ht = Decimal('0.00')
        total_tva = Decimal('0.00')
        for item in cart_items or []:
            p = max(Decimal('0.00'), cls.to_decimal(item.get('price', 0)))
            q = max(Decimal('0.0000'), cls.to_decimal(item.get('qty', 0)))
            line_ht = cls.quantize_money(p * q)
            total_ht += line_ht
            if is_invoice_mode:
                t_rate = max(Decimal('0.00'), cls.to_decimal(item.get('tva', 0)))
                line_tva = cls.quantize_money(line_ht * (t_rate / Decimal('100')))
                total_tva += line_tva
        return cls.quantize_money(total_ht), cls.quantize_money(total_tva)

    @classmethod
    def validate_item_bounds(cls, qty, price=0, tva=0) -> tuple:
        q = cls.to_decimal(qty)
        p = cls.to_decimal(price)
        t = cls.to_decimal(tva)
        if q <= Decimal('0') or q > MAX_QTY_LIMIT:
            return False, f'Quantité invalide : doit être comprise entre 0 et {int(MAX_QTY_LIMIT):,}.'
        if p < Decimal('0') or p >= MAX_AMOUNT_LIMIT:
            return False, 'Prix unitaire invalide ou hors limites autorisées.'
        if t < Decimal('0') or t > MAX_PERCENT_LIMIT:
            return False, 'Le taux de TVA doit être compris entre 0% et 100%.'
        return True, ''

    @classmethod
    def validate_transaction_bounds(cls, total_amount, paid_amount=0) -> tuple:
        tot = cls.to_decimal(total_amount)
        paid = cls.to_decimal(paid_amount)
        if tot < Decimal('0') or tot >= MAX_AMOUNT_LIMIT:
            return False, 'Le montant total dépasse la limite autorisée par le serveur.'
        if paid < Decimal('0') or paid >= MAX_AMOUNT_LIMIT:
            return False, 'Le montant payé dépasse la limite autorisée par le serveur.'
        return True, ''


# =================== 4. STOCKAGE LOCAL SÉCURISÉ & FILTRE KALMAN GPS=============================


def load_safe_store(data_dir: str, filename: str) -> JsonStore:
    path = os.path.join(data_dir, filename)
    try:
        return JsonStore(path)
    except Exception:
        try:
            if os.path.exists(path):
                os.remove(path)
        except Exception:
            pass
        try:
            return JsonStore(path)
        except Exception:
            import tempfile
            return JsonStore(os.path.join(tempfile.gettempdir(), f'fallback_{filename}'))


class KalmanLatLon:
    def __init__(self, q_metres_per_second: float):
        self.q_mps = q_metres_per_second
        self.timestamp_ms = 0
        self.lat = 0.0
        self.lon = 0.0
        self.variance = -1.0

    def process(self, lat_measurement: float, lon_measurement: float, accuracy: float, time_stamp_ms: float):
        if self.variance < 0:
            self.timestamp_ms = time_stamp_ms
            self.lat = lat_measurement
            self.lon = lon_measurement
            self.variance = accuracy * accuracy
        else:
            time_inc_ms = time_stamp_ms - self.timestamp_ms
            if time_inc_ms > 0:
                self.variance += time_inc_ms * self.q_mps * self.q_mps / 1000.0
                self.timestamp_ms = time_stamp_ms
            k_gain = self.variance / (self.variance + accuracy * accuracy)
            self.lat += k_gain * (lat_measurement - self.lat)
            self.lon += k_gain * (lon_measurement - self.lon)
            self.variance = (1.0 - k_gain) * self.variance
        return self.lat, self.lon


# ================ 5. CLIENT HTTP / API UNIFIÉ (PIN AUTOMATIQUE & CLASSIFICATION D'ERREURS)==========================


class CustomUrlRequest(OriginalUrlRequest):

    def __init__(self, url, **kwargs):
        app = MDApp.get_running_app()
        headers = dict(kwargs.get('req_headers') or {})
        headers.setdefault('Content-type', 'application/json')
        headers.setdefault('Accept', 'application/json')
        headers.setdefault('User-Agent', 'MagProMobile/Android')
        if 'X-Server-PIN' not in headers and app and getattr(app, 'store', None) and app.store.exists('config'):
            pin = str(app.store.get('config').get('server_pin', '') or '').strip()
            if pin:
                headers['X-Server-PIN'] = pin
        kwargs['req_headers'] = headers
        kwargs['verify'] = False
        super().__init__(url, **kwargs)


UrlRequest = CustomUrlRequest


class ApiClient:

    @staticmethod
    def build_base_url(host: str) -> str:
        clean = str(host or '').strip().rstrip('/')
        if not clean:
            return ''
        if re.search('[a-zA-Z]', clean):
            no_proto = clean.replace('https://', '').replace('http://', '').strip('/')
            return f'https://{no_proto}'
        no_proto = clean.replace('http://', '').replace('https://', '').strip('/')
        return f'http://{no_proto}:{API_PORT}'

    @staticmethod
    def candidate_urls(local_ip: str, ext_ip: str, path: str) -> list:
        urls = []
        clean_ext = str(ext_ip or '').strip().rstrip('/').replace('https://', '').replace('http://', '')
        clean_loc = str(local_ip or '').strip().rstrip('/').replace('http://', '').replace('https://', '')
        p = path if path.startswith('/') else f'/{path}'
        if clean_ext:
            if re.search('[a-zA-Z]', clean_ext):
                urls.extend([f'https://{clean_ext}{p}', f'http://{clean_ext}{p}'])
            else:
                urls.extend([f'http://{clean_ext}:{API_PORT}{p}', f'http://{clean_ext}{p}'])
        if clean_loc:
            urls.extend([f'http://{clean_loc}:{API_PORT}{p}', f'http://{clean_loc}{p}'])
        return urls

    @staticmethod
    def build_headers(pin: str = '', extra: dict = None) -> dict:
        headers = {
            'Content-type': 'application/json',
            'Accept': 'application/json',
            'User-Agent': 'MagProMobile/Android',
        }
        if not pin:
            app = MDApp.get_running_app()
            if app and getattr(app, 'store', None) and app.store.exists('config'):
                pin = str(app.store.get('config').get('server_pin', '') or '').strip()
        if pin:
            headers['X-Server-PIN'] = str(pin).strip()
        if extra:
            headers.update(extra)
        return headers

    @staticmethod
    def extract_error_message(req, result) -> tuple:
        status_code = getattr(req, 'resp_status', None) if req else None
        raw_msg = ''
        if isinstance(result, dict):
            raw_msg = result.get('message') or result.get('error') or ''
        elif isinstance(result, bytes):
            try:
                parsed = json.loads(result.decode('utf-8', errors='ignore'))
                if isinstance(parsed, dict):
                    raw_msg = parsed.get('message') or parsed.get('error') or ''
            except Exception:
                raw_msg = result.decode('utf-8', errors='ignore')[:200]
        elif isinstance(result, str):
            try:
                parsed = json.loads(result)
                if isinstance(parsed, dict):
                    raw_msg = parsed.get('message') or parsed.get('error') or ''
            except Exception:
                raw_msg = result[:200]

        if status_code in (400, 401, 403, 404, 409, 422, 429, 500):
            if raw_msg:
                return True, ServerProtocol.translate_server_error_fr(raw_msg)
            if status_code == 403:
                return True, 'Accès refusé : Code PIN serveur invalide.'
            if status_code == 401:
                return True, 'Authentification requise ou refusée.'
            return True, f'Opération refusée par le serveur (Code {status_code}).'

        if isinstance(result, dict) and result.get('status') == 'error':
            return True, ServerProtocol.translate_server_error_fr(raw_msg)

        if status_code in (502, 503, 504) or status_code is None:
            return False, 'Serveur inaccessible ou délai dépassé.'

        return False, ServerProtocol.translate_server_error_fr(raw_msg)


# ====================== 6. LANGAGE KV & WIDGETS PERSONNALISÉS ===============================

KV_BUILDER = '''
<ProductRecycleItem>:
    orientation: 'vertical'
    size_hint_y: None
    height: dp(96)
    padding: 0
    spacing: 0

    MDCard:
        orientation: 'horizontal'
        padding: [dp(12), dp(10)]
        spacing: dp(12)
        radius: [14]
        elevation: 0
        line_color: (0.89, 0.91, 0.94, 1)
        line_width: 1
        ripple_behavior: True
        on_release: root.on_tap()
        md_bg_color: (1, 1, 1, 1)

        MDCard:
            size_hint: None, None
            size: dp(54), dp(54)
            radius: [12]
            elevation: 0
            md_bg_color: root.thumb_bg
            line_color: (0.88, 0.91, 0.95, 1)
            line_width: 1
            pos_hint: {'center_y': .5}
            ripple_behavior: True
            on_release: root.on_zoom()

            MDFloatLayout:
                MDIcon:
                    icon: root.icon_name
                    theme_text_color: "Custom"
                    text_color: root.icon_color
                    size_hint: None, None
                    size: dp(32), dp(32)
                    halign: "center"
                    valign: "middle"
                    pos_hint: {'center_x': .5, 'center_y': .5}
                    font_size: '28sp'
                    opacity: 0 if root.image_source else 1

                FitImage:
                    source: root.image_source if root.image_source else ''
                    radius: [11]
                    mipmap: True
                    opacity: 1 if root.image_source else 0
                    pos_hint: {'center_x': .5, 'center_y': .5}

        MDBoxLayout:
            orientation: 'vertical'
            size_hint_y: 1
            spacing: dp(4)

            MDLabel:
                text: root.text_name
                font_style: "Subtitle1"
                bold: True
                size_hint_y: 1
                text_size: self.size
                valign: 'center'
                halign: 'left'
                max_lines: 2
                shorten: False
                font_size: '15sp'
                theme_text_color: "Custom"
                text_color: (0.1, 0.12, 0.16, 1)
                font_name: 'ArabicFont'

            MDBoxLayout:
                orientation: 'horizontal'
                size_hint_y: None
                height: dp(28)
                spacing: dp(8)

                MDLabel:
                    text: root.text_price
                    font_style: "H6"
                    theme_text_color: "Custom"
                    text_color: root.price_color
                    bold: True
                    size_hint_x: 0.54
                    size_hint_y: 1
                    text_size: self.size
                    valign: 'center'
                    halign: 'left'
                    max_lines: 1
                    font_size: '17sp'
                    font_name: 'ArabicFont'

                MDBoxLayout:
                    size_hint_x: 0.46
                    size_hint_y: None
                    height: dp(26)
                    padding: [dp(6), 0]
                    pos_hint: {'center_y': .5}
                    canvas.before:
                        Color:
                            rgba: root.stock_bg
                        RoundedRectangle:
                            pos: self.pos
                            size: self.size
                            radius: [dp(8)]

                    MDLabel:
                        text: root.text_stock
                        theme_text_color: "Custom"
                        text_color: root.stock_color
                        size_hint_y: 1
                        text_size: self.size
                        halign: 'center'
                        valign: 'center'
                        bold: True
                        max_lines: 1
                        shorten: True
                        shorten_from: 'right'
                        font_size: '11.5sp'
                        font_name: 'ArabicFont'

<ProductRecycleView>:
    viewclass: 'ProductRecycleItem'
    RecycleBoxLayout:
        default_size: None, dp(96)
        default_size_hint: 1, None
        size_hint_y: None
        height: self.minimum_height
        orientation: 'vertical'
        spacing: dp(8)
        padding: [dp(12), dp(10), dp(12), dp(12)]

<HistoryRecycleItem>:
    orientation: "vertical"
    size_hint_y: None
    height: dp(118)
    padding: [dp(12), dp(10)]
    spacing: dp(6)
    radius: [14]
    elevation: 0
    line_color: (0.87, 0.89, 0.93, 1)
    line_width: 1
    ripple_behavior: True
    md_bg_color: root.bg_color
    on_release: root.on_tap()

    MDBoxLayout:
        orientation: "horizontal"
        size_hint_y: None
        height: dp(36)
        spacing: dp(10)

        MDFloatLayout:
            size_hint: None, None
            size: dp(36), dp(36)
            pos_hint: {"center_y": .5}
            canvas.before:
                Color:
                    rgba: (1, 1, 1, 0.92)
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(18)]

            MDIcon:
                icon: root.icon_name
                theme_text_color: "Custom"
                text_color: root.icon_color
                size_hint: None, None
                size: dp(22), dp(22)
                halign: "center"
                valign: "middle"
                pos_hint: {"center_x": .5, "center_y": .5}
                font_size: "20sp"

        MDBoxLayout:
            orientation: "vertical"
            spacing: dp(1)
            pos_hint: {"center_y": .5}

            MDLabel:
                text: root.text_type
                bold: True
                font_style: "Subtitle1"
                font_size: "15sp"
                theme_text_color: "Primary"
                font_name: 'ArabicFont'
                halign: "left"
                size_hint_y: None
                height: dp(20)

            MDLabel:
                text: root.text_ref
                font_style: "Caption"
                font_size: "11.5sp"
                theme_text_color: "Secondary"
                font_name: 'ArabicFont'
                halign: "left"
                size_hint_y: None
                height: dp(15) if root.text_ref else 0
                opacity: 1 if root.text_ref else 0

    MDLabel:
        text: root.text_entity
        font_style: "Subtitle1"
        font_size: "15sp"
        bold: True
        theme_text_color: "Custom"
        text_color: (0.1, 0.12, 0.16, 1)
        font_name: 'ArabicFont'
        size_hint_y: 1
        text_size: self.size
        valign: "center"
        halign: "left"
        max_lines: 2
        shorten: False

    MDBoxLayout:
        orientation: "horizontal"
        size_hint_y: None
        height: dp(22) if (root.text_date or root.text_amount) else 0
        opacity: 1 if (root.text_date or root.text_amount) else 0

        MDLabel:
            text: root.text_date
            font_style: "Caption"
            font_size: "11.5sp"
            theme_text_color: "Hint"
            halign: "left"
            valign: "center"
            size_hint_x: 0.45
            font_name: 'ArabicFont'

        MDLabel:
            text: root.text_amount
            font_style: "Subtitle1"
            bold: True
            theme_text_color: "Custom"
            text_color: root.icon_color
            halign: "right"
            valign: "center"
            font_size: "16sp"
            size_hint_x: 0.55
            font_name: 'ArabicFont'

<HistoryRecycleView>:
    viewclass: 'HistoryRecycleItem'
    RecycleBoxLayout:
        default_size: None, dp(118)
        default_size_hint: 1, None
        size_hint_y: None
        height: self.minimum_height
        orientation: 'vertical'
        spacing: dp(8)
        padding: [dp(2), dp(4)]

<EntityRecycleItem>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(86)
    padding: [dp(12), dp(8)]
    spacing: dp(12)
    ripple_behavior: True
    md_bg_color: root.bg_color
    line_color: (0.89, 0.91, 0.94, 1)
    line_width: 1
    radius: [12]
    elevation: 0
    on_release: root.on_tap()

    MDFloatLayout:
        size_hint: None, None
        size: dp(44), dp(44)
        pos_hint: {"center_y": .5}
        canvas.before:
            Color:
                rgba: root.icon_bg
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [dp(22)]

        MDIcon:
            icon: root.icon_name
            theme_text_color: "Custom"
            text_color: root.icon_color
            size_hint: None, None
            size: dp(26), dp(26)
            halign: "center"
            valign: "middle"
            pos_hint: {"center_x": .5, "center_y": .5}
            font_size: "24sp"

    MDBoxLayout:
        orientation: "vertical"
        size_hint_x: 1
        size_hint_y: 1
        spacing: dp(2)

        MDLabel:
            text: root.text_name
            bold: True
            font_style: "Subtitle1"
            font_size: "15sp"
            font_name: 'ArabicFont'
            theme_text_color: "Custom"
            text_color: (0.1, 0.12, 0.16, 1)
            size_hint_y: 1
            text_size: self.size
            valign: "center"
            halign: "left"
            max_lines: 2
            shorten: False

        MDLabel:
            text: root.text_balance
            font_style: "Caption"
            font_name: 'ArabicFont'
            markup: True
            theme_text_color: "Secondary"
            size_hint_y: None
            height: dp(18)

    MDIcon:
        icon: "chevron-right"
        theme_text_color: "Hint"
        font_size: "22sp"
        size_hint_x: None
        width: dp(22)
        pos_hint: {"center_y": .5}

<EntityRecycleView>:
    viewclass: 'EntityRecycleItem'
    RecycleBoxLayout:
        default_size: None, dp(86)
        default_size_hint: 1, None
        size_hint_y: None
        height: self.minimum_height
        orientation: 'vertical'
        spacing: dp(6)
        padding: [dp(2), dp(4)]

<MgmtEntityRecycleItem>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(88)
    padding: [dp(12), dp(8)]
    spacing: dp(10)
    ripple_behavior: True
    md_bg_color: root.bg_color
    line_color: (0.89, 0.91, 0.94, 1)
    line_width: 1
    radius: [12]
    elevation: 0
    on_release: root.on_pay()

    MDFloatLayout:
        size_hint: None, None
        size: dp(42), dp(42)
        pos_hint: {"center_y": .5}
        canvas.before:
            Color:
                rgba: (0.93, 0.95, 0.98, 1)
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [dp(21)]

        MDIcon:
            icon: "account-circle"
            theme_text_color: "Custom"
            text_color: (0.35, 0.42, 0.52, 1)
            size_hint: None, None
            size: dp(26), dp(26)
            halign: "center"
            valign: "middle"
            pos_hint: {"center_x": .5, "center_y": .5}
            font_size: "24sp"

    MDBoxLayout:
        orientation: "vertical"
        size_hint_x: 1
        size_hint_y: 1
        spacing: dp(2)

        MDLabel:
            text: root.text_name
            bold: True
            font_style: "Subtitle1"
            font_size: "15sp"
            font_name: 'ArabicFont'
            theme_text_color: "Custom"
            text_color: (0.1, 0.12, 0.16, 1)
            size_hint_y: 1
            text_size: self.size
            valign: "center"
            halign: "left"
            max_lines: 2
            shorten: False

        MDLabel:
            text: root.text_balance
            font_style: "Caption"
            font_name: 'ArabicFont'
            markup: True
            theme_text_color: "Secondary"
            halign: "left"
            size_hint_y: None
            height: dp(18)

    MDCard:
        id: btn_hist
        size_hint: None, None
        size: dp(38), dp(38)
        radius: [19]
        elevation: 0
        md_bg_color: (0.88, 0.96, 0.96, 1)
        ripple_behavior: True
        pos_hint: {"center_y": .5}
        on_release: root.on_history()

        MDFloatLayout:
            MDIcon:
                icon: "history"
                theme_text_color: "Custom"
                text_color: (0, 0.5, 0.55, 1)
                size_hint: None, None
                size: dp(22), dp(22)
                halign: "center"
                valign: "middle"
                pos_hint: {"center_x": .5, "center_y": .5}
                font_size: "21sp"

<MgmtEntityRecycleView>:
    viewclass: 'MgmtEntityRecycleItem'
    RecycleBoxLayout:
        default_size: None, dp(88)
        default_size_hint: 1, None
        size_hint_y: None
        height: self.minimum_height
        orientation: 'vertical'
        spacing: dp(6)
        padding: [dp(2), dp(4)]

<CartRecycleItem>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(96)
    padding: [dp(12), dp(10), dp(10), dp(10)]
    spacing: dp(10)
    md_bg_color: 1, 1, 1, 1
    line_color: (0.89, 0.91, 0.94, 1)
    line_width: 1
    radius: [14]
    elevation: 0
    ripple_behavior: True
    on_release: root.on_tap()

    MDFloatLayout:
        size_hint: None, None
        size: dp(42), dp(42)
        pos_hint: {"center_y": .5}
        canvas.before:
            Color:
                rgba: (0.92, 0.95, 1, 1)
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [dp(12)]

        MDIcon:
            icon: root.badge_icon
            theme_text_color: "Custom"
            text_color: (0.1, 0.45, 0.85, 1)
            size_hint: None, None
            size: dp(24), dp(24)
            halign: "center"
            valign: "middle"
            pos_hint: {"center_x": .5, "center_y": .5}
            font_size: "22sp"

    MDBoxLayout:
        orientation: "vertical"
        size_hint_y: 1
        spacing: dp(4)

        MDLabel:
            text: root.text_name
            font_style: "Subtitle1"
            font_size: "15sp"
            bold: True
            theme_text_color: "Custom"
            text_color: (0.1, 0.12, 0.16, 1)
            size_hint_y: 1
            text_size: self.size
            valign: "center"
            halign: "left"
            max_lines: 2
            shorten: False
            font_name: 'ArabicFont'

        MDBoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(24)
            spacing: dp(6)

            MDLabel:
                text: root.text_details
                font_size: "13sp"
                theme_text_color: "Custom"
                text_color: (0.42, 0.46, 0.52, 1) if root.text_subtotal else root.details_color
                bold: False if root.text_subtotal else True
                size_hint_x: 0.56 if root.text_subtotal else 1
                size_hint_y: 1
                text_size: self.size
                valign: "center"
                halign: "left"
                max_lines: 1
                shorten: True
                shorten_from: "right"
                font_name: 'ArabicFont'

            MDLabel:
                text: root.text_subtotal
                font_size: "14sp"
                theme_text_color: "Custom"
                text_color: root.details_color
                bold: True
                size_hint_x: 0.44 if root.text_subtotal else 0
                size_hint_y: 1
                text_size: self.size
                valign: "center"
                halign: "right"
                max_lines: 1
                opacity: 1 if root.text_subtotal else 0
                font_name: 'ArabicFont'

    MDFloatLayout:
        size_hint: None, None
        size: dp(38) if root.can_delete else 0, dp(38) if root.can_delete else 0
        opacity: 1 if root.can_delete else 0
        disabled: not root.can_delete
        pos_hint: {"center_y": .5}
        canvas.before:
            Color:
                rgba: (1, 0.93, 0.93, 1) if root.can_delete else (0, 0, 0, 0)
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [dp(10)]

        MDIconButton:
            icon: "trash-can-outline"
            theme_text_color: "Custom"
            text_color: (0.85, 0.14, 0.14, 1)
            pos_hint: {"center_x": .5, "center_y": .5}
            icon_size: "20sp"
            disabled: not root.can_delete
            on_release: root.on_delete()

<CartRecycleView>:
    viewclass: 'CartRecycleItem'
    RecycleBoxLayout:
        default_size: None, dp(96)
        default_size_hint: 1, None
        size_hint_y: None
        height: self.minimum_height
        orientation: 'vertical'
        spacing: dp(8)
        padding: [dp(12), dp(10), dp(12), dp(12)]

<RemoteStockItemRV@MDCard>:
    orientation: 'horizontal'
    padding: [dp(12), dp(8)]
    spacing: dp(10)
    size_hint_y: None
    height: dp(64)
    radius: [12]
    elevation: 0
    md_bg_color: 1, 1, 1, 1
    line_color: (0.89, 0.91, 0.94, 1)
    line_width: 1
    name_str: ''
    qty_str: ''
    qty_color: 0, 0, 0, 1

    MDLabel:
        text: root.name_str
        font_style: "Subtitle2"
        bold: True
        theme_text_color: "Primary"
        size_hint_x: 0.65
        valign: "center"
        max_lines: 2
        font_name: 'ArabicFont'

    MDLabel:
        text: root.qty_str
        font_style: "Subtitle1"
        bold: True
        theme_text_color: "Custom"
        text_color: root.qty_color
        halign: "right"
        valign: "center"
        size_hint_x: 0.35
        font_name: 'ArabicFont'

<RemoteStockRV>:
    viewclass: 'RemoteStockItemRV'
    RecycleBoxLayout:
        default_size: None, dp(64)
        default_size_hint: 1, None
        size_hint_y: None
        height: self.minimum_height
        orientation: 'vertical'
        spacing: dp(6)
        padding: [dp(2), dp(4)]
'''


class NoMenuTextField(MDTextField):
    def _show_cut_copy_paste(self, pos, selection, mode=None):
        pass

    def on_double_tap(self):
        pass


class SmartTextField(MDTextField):
    _HARAKAT_RE = re.compile('[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]')

    def __init__(self, **kwargs):
        kwargs.setdefault('font_name', 'ArabicFont')
        kwargs.setdefault('font_name_hint_text', 'ArabicFont')
        kwargs.setdefault('keyboard_suggestions', False)
        self._raw_text = str(kwargs.get('text', '') or '')
        self._logical_cursor = len(self._raw_text)
        self._expected_visual_col = None
        self._updating_display = False
        self._cursor_ev = None
        self.base_direction = 'ltr'
        self.halign = 'left'
        super().__init__(**kwargs)
        self.font_name = 'ArabicFont'
        self.font_name_hint_text = 'ArabicFont'
        self.keyboard_suggestions = False
        if self._raw_text and not self.password:
            self._update_display()
        elif self.password:
            self._expected_visual_col = len(self._raw_text)
        Clock.schedule_once(self._sync_hint_position, 0)

    def _apply_input_filter(self, substring: str, from_undo: bool = False, base_text: str = None, insert_pos: int = None) -> str:
        flt = getattr(self, 'input_filter', None)
        if not flt or not substring:
            return substring
        if callable(flt):
            return flt(substring, from_undo)
        cur_text = self._raw_text if base_text is None else base_text
        pos = len(cur_text) if insert_pos is None else insert_pos
        if flt == 'int':
            out = []
            has_minus = '-' in cur_text
            for idx, ch in enumerate(substring):
                if ch in '0123456789':
                    out.append(ch)
                elif ch == '-' and pos == 0 and not has_minus and idx == 0 and not out:
                    out.append(ch)
                    has_minus = True
            return ''.join(out)
        if flt == 'float':
            out = []
            has_dot = '.' in cur_text
            has_minus = '-' in cur_text
            for idx, ch in enumerate(substring):
                if ch in '0123456789':
                    out.append(ch)
                elif ch == '.' and not has_dot:
                    out.append(ch)
                    has_dot = True
                elif ch == '-' and pos == 0 and not has_minus and idx == 0 and not out:
                    out.append(ch)
                    has_minus = True
            return ''.join(out)
        return substring

    @classmethod
    def _clean_raw_map(cls, raw: str) -> tuple:
        if not cls._HARAKAT_RE.search(raw):
            return raw, None
        clean_chars = []
        clean_to_raw = []
        for idx, ch in enumerate(raw):
            if _INPUT_RESHAPER.reshape(ch):
                clean_chars.append(ch)
                clean_to_raw.append(idx)
        clean_to_raw.append(len(raw))
        return ''.join(clean_chars), clean_to_raw

    @staticmethod
    def _build_bidi_segments(clean_raw: str) -> tuple:
        n = len(clean_raw)
        if n == 0:
            return False, []
        base_rtl = False
        for ch in clean_raw:
            if ('\u0590' <= ch <= '\u08ff') or ('\ufb50' <= ch <= '\ufeff'):
                base_rtl = True
                break
            if ('A' <= ch <= 'Z') or ('a' <= ch <= 'z'):
                base_rtl = False
                break

        classes = []
        for ch in clean_raw:
            if ('A' <= ch <= 'Z') or ('a' <= ch <= 'z'):
                classes.append('L')
            elif '0' <= ch <= '9':
                classes.append('EN')
            elif ('\u0590' <= ch <= '\u08ff') or ('\ufb50' <= ch <= '\ufeff'):
                classes.append('R')
            else:
                classes.append('N')

        for i in range(n):
            if classes[i] == 'N':
                prev_c = classes[i - 1] if i > 0 else None
                next_c = classes[i + 1] if i + 1 < n else None
                if prev_c == 'L' and next_c == 'L':
                    classes[i] = 'L'
                elif clean_raw[i] in '.,/-:' and prev_c == 'EN' and next_c == 'EN':
                    classes[i] = 'EN'

        segments = []
        i = 0
        while i < n:
            if classes[i] == 'L':
                j = i + 1
                while j < n and classes[j] == 'L':
                    j += 1
                segments.append(('LTR', i, j))
                i = j
            elif classes[i] == 'EN':
                j = i + 1
                while j < n and classes[j] == 'EN':
                    j += 1
                segments.append(('LTR', i, j))
                i = j
            else:
                j = i + 1
                while j < n and classes[j] in ('R', 'N'):
                    j += 1
                segments.append(('RTL', i, j))
                i = j

        ordered = list(reversed(segments)) if base_rtl else segments
        placed = []
        cur_v = 0
        for kind, s, e in ordered:
            seg_len = e - s
            placed.append((kind, s, e, cur_v, cur_v + seg_len))
            cur_v += seg_len
        return base_rtl, placed

    @classmethod
    def _visual_to_logical(cls, v_idx: int, raw: str, visual_text: str) -> int:
        if not raw:
            return 0
        v_idx = max(0, min(len(visual_text), int(v_idx)))
        if not _AR_RAW_RE.search(raw):
            return max(0, min(len(raw), v_idx))

        v_clean = sum(1 for ch in visual_text[:v_idx] if ch != _AR_ANTI_LIGATURE)
        clean_raw, clean_to_raw = cls._clean_raw_map(raw)
        n = len(clean_raw)
        if n == 0:
            return 0
        v_clean = max(0, min(n, v_clean))

        _, placed = cls._build_bidi_segments(clean_raw)
        l_clean = n
        for kind, s, e, vs, ve in placed:
            if vs <= v_clean <= ve:
                if kind == 'LTR':
                    if v_clean == vs and vs > 0:
                        continue
                    l_clean = s + (v_clean - vs)
                else:
                    l_clean = e - (v_clean - vs)
                break

        l_clean = max(0, min(n, l_clean))
        return clean_to_raw[l_clean] if clean_to_raw is not None else l_clean

    @classmethod
    def _logical_to_visual(cls, l_idx: int, raw: str, visual_text: str) -> int:
        if not raw or not visual_text:
            return 0
        l_idx = max(0, min(len(raw), int(l_idx)))
        if not _AR_RAW_RE.search(raw):
            return max(0, min(len(visual_text), l_idx))

        clean_raw, clean_to_raw = cls._clean_raw_map(raw)
        n = len(clean_raw)
        if n == 0:
            return 0
        if clean_to_raw is not None:
            l_clean = 0
            for ci, r_pos in enumerate(clean_to_raw):
                if r_pos <= l_idx:
                    l_clean = ci
                else:
                    break
            l_clean = min(n, l_clean)
        else:
            l_clean = l_idx

        _, placed = cls._build_bidi_segments(clean_raw)
        v_clean = 0
        if l_clean == 0:
            for kind, s, e, vs, ve in placed:
                if s == 0:
                    v_clean = ve if kind == 'RTL' else vs
                    break
        else:
            target_c = l_clean - 1
            for kind, s, e, vs, ve in placed:
                if s <= target_c < e:
                    v_clean = (vs + (l_clean - s)) if kind == 'LTR' else (vs + (e - l_clean))
                    break

        if _AR_ANTI_LIGATURE not in visual_text:
            return max(0, min(len(visual_text), v_clean))

        count = 0
        for idx, ch in enumerate(visual_text):
            if count >= v_clean:
                return idx
            if ch != _AR_ANTI_LIGATURE:
                count += 1
        return len(visual_text)

    def _sync_logical_cursor_from_widget(self):
        if self._cursor_ev is not None:
            return
        cur_v = self.cursor_index()
        if self._expected_visual_col is not None and cur_v == self._expected_visual_col:
            return
        if self._expected_visual_col is None and not self.focus:
            return
        self._logical_cursor = self._visual_to_logical(cur_v, self._raw_text, self.text or '')

    def _get_logical_selection_range(self):
        if not getattr(self, 'selection_text', ''):
            return None
        s_from = self.selection_from
        s_to = self.selection_to
        if s_from == s_to:
            return None
        v_a = min(s_from, s_to)
        v_b = max(s_from, s_to)
        if v_a == 0 and v_b >= len(self.text):
            return 0, len(self._raw_text)
        l_a = self._visual_to_logical(v_a, self._raw_text, self.text or '')
        l_b = self._visual_to_logical(v_b, self._raw_text, self.text or '')
        return min(l_a, l_b), max(l_a, l_b)

    def set_raw_value(self, value: str):
        raw = str(value or '')
        if not self.password and getattr(self, 'input_filter', None):
            raw = self._apply_input_filter(raw, False, base_text='', insert_pos=0)
        self._raw_text = raw
        self._logical_cursor = len(self._raw_text)
        if self.password:
            self._updating_display = True
            try:
                self.text = self._raw_text
                self._expected_visual_col = len(self.text)
            finally:
                self._updating_display = False
            Clock.schedule_once(self._sync_hint_position, 0)
        else:
            self._update_display()

    def insert_text(self, substring, from_undo=False):
        if self.password:
            super().insert_text(substring, from_undo=from_undo)
            self._raw_text = self.text or ''
            self._logical_cursor = self.cursor_index()
            self._expected_visual_col = self._logical_cursor
            return
        if not substring:
            return
        sel = self._get_logical_selection_range()
        if sel is not None:
            lo, hi = sel
            base = self._raw_text[:lo] + self._raw_text[hi:]
            pos = lo
            self.cancel_selection()
        else:
            self._sync_logical_cursor_from_widget()
            pos = max(0, min(len(self._raw_text), self._logical_cursor))
            base = self._raw_text

        filtered = self._apply_input_filter(substring, from_undo, base_text=base, insert_pos=pos)
        if not filtered:
            if sel is not None:
                self._raw_text = base
                self._logical_cursor = pos
                self._update_display()
            return
        self._raw_text = base[:pos] + filtered + base[pos:]
        self._logical_cursor = pos + len(filtered)
        self._update_display()

    def do_backspace(self, from_undo=False, mode='bkspc'):
        if self.password:
            super().do_backspace(from_undo=from_undo, mode=mode)
            self._raw_text = self.text or ''
            self._logical_cursor = self.cursor_index()
            self._expected_visual_col = self._logical_cursor
            return
        if not self._raw_text:
            return
        sel = self._get_logical_selection_range()
        if sel is not None:
            lo, hi = sel
            self.cancel_selection()
            self._raw_text = self._raw_text[:lo] + self._raw_text[hi:]
            self._logical_cursor = lo
            self._update_display()
            return

        self._sync_logical_cursor_from_widget()
        pos = max(0, min(len(self._raw_text), self._logical_cursor))
        if mode == 'del':
            if pos >= len(self._raw_text):
                return
            self._raw_text = self._raw_text[:pos] + self._raw_text[pos + 1:]
            self._logical_cursor = pos
        else:
            if pos <= 0:
                return
            self._raw_text = self._raw_text[:pos - 1] + self._raw_text[pos:]
            self._logical_cursor = pos - 1
        self._update_display()

    def _update_display(self):
        self._updating_display = True
        try:
            self.text = ar_visual(self._raw_text, _INPUT_RESHAPER) if self._raw_text else ''
            self._update_alignment(self._raw_text)
        finally:
            self._updating_display = False
        target_v = self._logical_to_visual(self._logical_cursor, self._raw_text, self.text)
        self._expected_visual_col = target_v
        if self._cursor_ev:
            self._cursor_ev.cancel()
        self._cursor_ev = Clock.schedule_once(lambda dt, tv=target_v: self._apply_visual_cursor(tv), 0)
        Clock.schedule_once(self._sync_hint_position, 0)

    def _apply_visual_cursor(self, target_v: int):
        self._cursor_ev = None
        safe_v = max(0, min(len(self.text), int(target_v)))
        self._expected_visual_col = safe_v
        self.cursor = self.get_cursor_from_index(safe_v)

    def _sync_hint_position(self, dt=0):
        if self.text and not self.focus:
            parent_on_text = getattr(super(), 'on_text', None)
            if callable(parent_on_text):
                parent_on_text(self, self.text)
            set_text_fn = getattr(self, 'set_text', None)
            if callable(set_text_fn):
                set_text_fn(self, self.text)
            set_labels_fn = getattr(self, 'set_objects_labels', None)
            if callable(set_labels_fn):
                set_labels_fn()

    def on_size(self, *args):
        parent_on_size = getattr(super(), 'on_size', None)
        if callable(parent_on_size):
            parent_on_size(*args)
        if self.text:
            Clock.schedule_once(self._sync_hint_position, 0)

    def _set_cursor_to_end(self, dt):
        self._cursor_ev = None
        target_v = self._logical_to_visual(len(self._raw_text), self._raw_text, self.text)
        self._expected_visual_col = target_v
        self.cursor = self.get_cursor_from_index(target_v)

    def _update_alignment(self, text: str):
        if not text:
            self.halign = 'left'
            self.base_direction = 'ltr'
            return
        has_arabic = bool(_AR_RAW_RE.search(text))
        self.halign = 'right' if has_arabic else 'left'
        self.base_direction = 'rtl' if has_arabic else 'ltr'

    def on_password(self, instance, value):
        parent_on_pw = getattr(super(), 'on_password', None)
        if callable(parent_on_pw):
            parent_on_pw(instance, value)
        if not value:
            self._raw_text = self.text or ''
            self._logical_cursor = self.cursor_index()
            self._expected_visual_col = self._logical_cursor

    def get_value(self) -> str:
        if self.password:
            return self.text or self._raw_text
        if not self._raw_text and self.text:
            return self.text
        return self._raw_text

    def clear(self):
        self.set_raw_value('')

    def on_text(self, instance, value):
        parent_on_text = getattr(super(), 'on_text', None)
        if callable(parent_on_text):
            parent_on_text(instance, value)
        if self._updating_display:
            return
        if self.password:
            self._raw_text = value or ''
            self._logical_cursor = len(self._raw_text)
            return
        if value == '' and self._raw_text != '':
            self._raw_text = ''
            self._logical_cursor = 0
            self._expected_visual_col = 0
            self._update_alignment('')


class CartRecycleItem(RecycleDataViewBehavior, MDCard):
    text_name = StringProperty('')
    text_details = StringProperty('')
    text_subtotal = StringProperty('')
    details_color = ListProperty([0.4, 0.4, 0.4, 1])
    badge_icon = StringProperty('package-variant')
    can_delete = BooleanProperty(True)
    raw_data = ObjectProperty(None, allownone=True)

    def refresh_view_attrs(self, rv, index, data):
        self.index = index
        self.text_name = ar_visual(data.get('name', ''))
        self.text_details = data.get('details', '')
        self.text_subtotal = data.get('subtotal', '')
        self.details_color = data.get('d_color', [0.4, 0.4, 0.4, 1])
        self.badge_icon = data.get('badge_icon', 'package-variant')
        self.can_delete = bool(data.get('can_delete', True))
        self.raw_data = data.get('raw_item')
        return super().refresh_view_attrs(rv, index, data)

    def on_tap(self):
        app = MDApp.get_running_app()
        if app and self.raw_data:
            app.edit_cart_item(self.raw_data)

    def on_delete(self):
        if not self.can_delete:
            return
        app = MDApp.get_running_app()
        if app and self.raw_data:
            app.remove_from_cart(self.raw_data)


class ProductRecycleItem(RecycleDataViewBehavior, MDBoxLayout):
    index = None
    text_name = StringProperty('')
    text_price = StringProperty('')
    text_stock = StringProperty('')
    icon_name = StringProperty('package-variant')
    icon_color = ListProperty([0, 0, 0, 1])
    price_color = ListProperty([0, 0, 0, 1])
    stock_color = ListProperty([0.15, 0.2, 0.25, 1])
    stock_bg = ListProperty([0.94, 0.95, 0.97, 1])
    thumb_bg = ListProperty([0.94, 0.96, 1, 1])
    image_source = StringProperty('')
    product_data = ObjectProperty(None, allownone=True)

    def refresh_view_attrs(self, rv, index, data):
        self.index = index
        self.text_name = data.get('text_name', '')
        self.text_price = data.get('text_price', '')
        self.text_stock = data.get('text_stock', '')
        self.icon_name = data.get('icon_name', 'package-variant')
        self.icon_color = data.get('icon_color', [0, 0, 0, 1])
        self.price_color = data.get('price_color', [0, 0, 0, 1])
        self.stock_color = data.get('stock_color', [0.15, 0.2, 0.25, 1])
        self.stock_bg = data.get('stock_bg', [0.94, 0.95, 0.97, 1])
        self.thumb_bg = data.get('thumb_bg', [0.94, 0.96, 1, 1])
        self.image_source = data.get('image_url', '')
        self.product_data = data.get('raw_data')
        return super().refresh_view_attrs(rv, index, data)

    def on_tap(self):
        app = MDApp.get_running_app()
        if app and self.product_data:
            app.open_add_to_cart_dialog(self.product_data, app.current_mode)

    def on_zoom(self):
        if self.image_source:
            app = MDApp.get_running_app()
            if app:
                app.show_zoomed_image(self.image_source, self.text_name)
        else:
            self.on_tap()


class HistoryRecycleItem(RecycleDataViewBehavior, MDCard):
    index = None
    text_type = StringProperty('')
    text_ref = StringProperty('')
    text_entity = StringProperty('')
    text_date = StringProperty('')
    text_amount = StringProperty('')
    icon_name = StringProperty('file')
    icon_color = ColorProperty([0, 0, 0, 1])
    bg_color = ColorProperty([1, 1, 1, 1])
    item_data = ObjectProperty(None, allownone=True)
    is_local = BooleanProperty(False)
    key = StringProperty('')

    def refresh_view_attrs(self, rv, index, data):
        self.index = index
        self.text_type = ar_visual(data.get('type_str', ''))
        self.text_ref = ar_visual(data.get('ref_str', ''))
        self.text_entity = ar_visual(data.get('entity_str', ''))
        self.text_date = data.get('date_str', '')
        self.text_amount = data.get('amount_text', '')
        self.icon_name = data.get('icon', 'file')
        self.icon_color = data.get('icon_color', [0, 0, 0, 1])
        self.bg_color = data.get('bg_color', [1, 1, 1, 1])
        self.item_data = data.get('raw_data')
        self.is_local = bool(data.get('is_local', False))
        self.key = data.get('key', '')
        return super().refresh_view_attrs(rv, index, data)

    def on_tap(self):
        app = MDApp.get_running_app()
        if not app:
            return
        if self.is_local and self.key:
            app.handle_pending_item(self.key)
        elif self.item_data:
            app.handle_server_history_item(self.item_data)


class MgmtEntityRecycleItem(RecycleDataViewBehavior, MDCard):
    index = None
    text_name = StringProperty('')
    text_balance = StringProperty('')
    bg_color = ColorProperty([1, 1, 1, 1])
    entity_data = ObjectProperty(None, allownone=True)
    _long_press_event = None
    _is_long_press = False
    _start_pos = (0, 0)

    def refresh_view_attrs(self, rv, index, data):
        self.index = index
        self.text_name = ar_visual(data.get('raw_name', ''))
        self.text_balance = data.get('balance_text', '')
        self.bg_color = data.get('bg_color', [1, 1, 1, 1])
        self.entity_data = data.get('raw_data')
        return super().refresh_view_attrs(rv, index, data)

    def _cancel_long_press(self):
        if self._long_press_event:
            self._long_press_event.cancel()
            self._long_press_event = None

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._is_long_press = False
            self._cancel_long_press()
            btn_hist = self.ids.get('btn_hist')
            if not (btn_hist and btn_hist.collide_point(*touch.pos)):
                self._start_pos = touch.pos
                self._long_press_event = Clock.schedule_once(lambda dt: self._trigger_long_press(), 0.55)
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self._long_press_event:
            if abs(touch.x - self._start_pos[0]) > dp(20) or abs(touch.y - self._start_pos[1]) > dp(20):
                self._cancel_long_press()
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        self._cancel_long_press()
        if self._is_long_press:
            self._is_long_press = False
            self.state = 'normal'
            touch.ungrab(self)
            return True
        return super().on_touch_up(touch)

    def _trigger_long_press(self):
        self._long_press_event = None
        app = MDApp.get_running_app()
        if app and getattr(app, 'entity_hist_dialog', None) and app.entity_hist_dialog.parent:
            return
        self._is_long_press = True
        self.state = 'normal'
        if app and self.entity_data:
            app.open_entity_edit_menu(self.entity_data)

    def on_pay(self):
        self._cancel_long_press()
        if self._is_long_press:
            return
        app = MDApp.get_running_app()
        if app and getattr(app, 'options_dialog', None) and app.options_dialog.parent:
            return
        if app and self.entity_data:
            app.start_direct_payment_from_manager(self.entity_data)

    def on_history(self):
        self._cancel_long_press()
        self._is_long_press = False
        self.state = 'normal'
        app = MDApp.get_running_app()
        if app and self.entity_data:
            app.open_entity_history_dialog(self.entity_data)


class EntityRecycleItem(RecycleDataViewBehavior, MDCard):
    index = None
    text_name = StringProperty('')
    text_balance = StringProperty('')
    icon_name = StringProperty('account')
    icon_color = ListProperty([0, 0, 0, 1])
    bg_color = ColorProperty([1, 1, 1, 1])
    icon_bg = ColorProperty([0.94, 0.96, 1, 1])
    entity_data = ObjectProperty(None, allownone=True)

    def refresh_view_attrs(self, rv, index, data):
        self.index = index
        self.text_name = ar_visual(data.get('raw_name', ''))
        self.text_balance = data.get('balance_text', '')
        self.icon_name = data.get('icon', 'account')
        self.icon_color = data.get('icon_color', [0, 0, 0, 1])
        self.bg_color = data.get('bg_color', [1, 1, 1, 1])
        self.icon_bg = data.get('icon_bg', [0.94, 0.96, 1, 1])
        self.entity_data = data.get('raw_data')
        return super().refresh_view_attrs(rv, index, data)

    def on_tap(self):
        app = MDApp.get_running_app()
        if app and self.entity_data:
            app.select_entity_from_rv(self.entity_data)


class _SmoothRecycleView(RecycleView):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.data = []
        self.loading_lock = False
        self._restoring_scroll = False
        self._scroll_gen = 0
        self.do_scroll_x = False
        self.do_scroll_y = True
        self.scroll_type = ['bars', 'content']
        self.bar_width = dp(6)
        self.scroll_distance = dp(8)
        self.scroll_timeout = 150
        self.scroll_wheel_distance = dp(72)
        Clock.schedule_once(self._configure_scroll_effect, 0)

    def _configure_scroll_effect(self, dt=0):
        if hasattr(self, 'effect_y') and self.effect_y:
            self.effect_y.friction = 0.08
            if hasattr(self.effect_y, 'min_velocity'):
                self.effect_y.min_velocity = dp(8)

    def on_scroll_move(self, touch):
        res = super().on_scroll_move(touch)
        self._clamp_velocity()
        return res

    def on_touch_up(self, touch):
        res = super().on_touch_up(touch)
        self._clamp_velocity()
        return res

    def _clamp_velocity(self):
        if hasattr(self, 'effect_y') and self.effect_y:
            max_v = dp(3200)
            vel = getattr(self.effect_y, 'velocity', 0)
            if vel > max_v:
                self.effect_y.velocity = max_v
            elif vel < -max_v:
                self.effect_y.velocity = -max_v


class CartRecycleView(_SmoothRecycleView):
    pass


class HistoryRecycleView(_SmoothRecycleView):
    def on_scroll_y(self, instance, value):
        if getattr(self, '_restoring_scroll', False):
            return
        app = MDApp.get_running_app()
        if not app:
            return
        if value <= 0.15 and not self.loading_lock and len(self.data) >= 15:
            if self is getattr(app, 'rv_history', None):
                if not getattr(app, 'is_loading_more_history', False) and getattr(app, 'history_page_offset', 0) < len(getattr(app, 'history_list_source', [])):
                    self.loading_lock = True
                    app.load_more_history()
            elif self is getattr(app, 'rv_entity_history', None):
                if not getattr(app, 'is_loading_more_eh', False) and getattr(app, 'eh_page_offset', 0) < len(getattr(app, 'eh_list_source', [])):
                    self.loading_lock = True
                    app.load_more_entity_history()


class MgmtEntityRecycleView(_SmoothRecycleView):
    def on_scroll_y(self, instance, value):
        if getattr(self, '_restoring_scroll', False):
            return
        app = MDApp.get_running_app()
        if not app:
            return
        if value <= 0.15 and not self.loading_lock and not getattr(app, 'is_loading_more_mgmt', False) and len(self.data) >= 15:
            if getattr(app, 'mgmt_page_offset', 0) < len(getattr(app, 'mgmt_list_source', [])):
                self.loading_lock = True
                app.load_more_mgmt_entities()


class EntityRecycleView(_SmoothRecycleView):
    def on_scroll_y(self, instance, value):
        if getattr(self, '_restoring_scroll', False):
            return
        app = MDApp.get_running_app()
        if not app:
            return
        if value <= 0.15 and not self.loading_lock and not getattr(app, 'is_loading_more_entity', False) and len(self.data) >= 15:
            if getattr(app, 'entity_page_offset', 0) < len(getattr(app, 'entity_list_source', [])):
                self.loading_lock = True
                app.load_more_entities()


class ProductRecycleView(_SmoothRecycleView):
    def on_scroll_y(self, instance, value):
        if getattr(self, '_restoring_scroll', False):
            return
        app = MDApp.get_running_app()
        if not app:
            return
        if value <= 0.15 and not self.loading_lock and not app.is_loading_more and len(self.data) >= 15:
            if app.current_page_offset < len(app.current_product_list_source):
                self.loading_lock = True
                app.load_more_products()


class RemoteStockRV(_SmoothRecycleView):
    def __init__(self, app_ref, **kwargs):
        super().__init__(**kwargs)
        self.app_ref = app_ref

    def on_scroll_y(self, instance, value):
        if getattr(self, '_restoring_scroll', False):
            return
        if value <= 0.12 and not getattr(self.app_ref, 'remote_stock_loading_lock', False) and len(self.data) >= 15:
            self.app_ref._load_more_remote_stock()


# ===================== 7. APPLICATION PRINCIPALE ==============================

class StockApp(MDApp):
    is_seller_mode = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.cart = []
        self.all_products_raw = []
        self.all_products_truck = None
        self.all_products_rc = []
        self.all_clients = []
        self.all_suppliers = []
        self.all_categories = ['Tout']
        self.last_ping = 0
        self.current_mode = 'sale'
        self.local_server_ip = '192.168.1.100'
        self.external_server_ip = ''
        self.active_server_ip = '192.168.1.100'
        self.current_user_name = 'ADMIN'
        self.user_sales_mode = LOC_STORE
        self.is_server_reachable = False
        self.is_offline_mode = False
        self.sync_paused = False
        self.selected_location = LOC_STORE
        self.selected_entity = None
        self.allow_negative_stock = False
        self.maps_enabled = False

        self.editing_transaction_key = None
        self.current_editing_server_id = None
        self.editing_payment_amount = None
        self.editing_payment_method = ''
        self.current_editing_date = None
        self.original_doc_type = None
        self.is_transaction_in_progress = False
        self.is_syncing_offline_data = False
        self.is_syncing_articles = False
        self.is_gps_syncing = False
        self.is_showing_alert = False

        self.current_product_list_source = []
        self.current_page_offset = 0
        self.batch_size = 50
        self.is_loading_more = False

        self.entity_list_source = []
        self.entity_page_offset = 0
        self.is_loading_more_entity = False
        self._entity_seq = 0
        self._entity_search_seq = 0

        self.mgmt_list_source = []
        self.mgmt_page_offset = 0
        self.is_loading_more_mgmt = False
        self._mgmt_seq = 0
        self._mgmt_search_seq = 0

        self.history_list_source = []
        self.history_page_offset = 0
        self.is_loading_more_history = False
        self._history_seq = 0
        self._history_local_rows = []

        self.eh_list_source = []
        self.eh_page_offset = 0
        self.is_loading_more_eh = False
        self._eh_seq = 0

        self.current_entity_type_mgmt = 'account'
        self.current_entity_sort = 'name'
        self.current_history_filter = 'ALL'

        self.offline_store = None
        self.cache_store = None
        self.store = None
        self.gps_store = None

        self.dialog = None
        self.pending_dialog = None
        self.srv_dialog = None
        self.pay_dialog = None
        self.edit_dialog = None
        self.entity_dialog = None
        self.mgmt_dialog = None
        self.ae_dialog = None
        self.bt_dialog = None
        self.scan_dialog = None
        self.stock_error_dialog = None
        self.server_alert_dialog = None
        self.status_bar_label = None
        self.status_bar_icon = None
        self.status_bar_bg = None
        self.rv_products = None

        self._notify_event = None
        self._heartbeat_event = None
        self._refresh_event = None
        self._search_event = None
        self._entity_search_event = None
        self._last_store_info_fetch = 0
        self._last_click_time = 0
        self._last_click_time_pay = 0
        self._last_cart_validate_time = 0

    @property
    def api_base(self) -> str:
        return ApiClient.build_base_url(self.active_server_ip)

    def fix_text(self, text) -> str:
        return ar_visual(text)

    def _fit_dialog(self, dlg, top_pad: float = 16, side_pad: float = 14, bottom_pad: float = 12, spacer_top: float = 8):
        if not dlg:
            return
        try:
            if 'container' in dlg.ids:
                dlg.ids.container.padding = [dp(side_pad), dp(top_pad), dp(side_pad), dp(bottom_pad)]
            if 'spacer_top_box' in dlg.ids:
                dlg.ids.spacer_top_box.padding = [0, dp(spacer_top), 0, 0]
        except Exception:
            pass

    def _ui_card_btn(
        self,
        text: str,
        bg_color,
        text_color=(1, 1, 1, 1),
        icon: str | None = None,
        height: float = 48,
        radius: float = 12,
        size_hint_x: float = 1,
        font_size: str = '14.5sp',
        border_color=None,
        elevation: int = 0,
        on_release=None,
    ) -> MDCard:
        btn = MDCard(
            orientation='horizontal',
            size_hint_x=size_hint_x,
            size_hint_y=None,
            height=dp(height),
            radius=[radius],
            elevation=elevation,
            md_bg_color=bg_color,
            ripple_behavior=True,
            spacing=dp(5),
            padding=[dp(6), 0],
        )
        if border_color is not None:
            btn.line_color = border_color
            btn.line_width = 1
        if on_release is not None:
            btn.bind(on_release=on_release)

        try:
            base_sp = float(str(font_size).lower().replace('sp', '').replace('dp', '').strip())
        except Exception:
            base_sp = 14.5

        btn.add_widget(MDBoxLayout())
        ico = None
        if icon:
            ico = MDIcon(
                icon=icon,
                theme_text_color='Custom',
                text_color=text_color,
                font_size='18sp',
                size_hint=(None, None),
                size=(dp(20), dp(20)),
                halign='center',
                valign='middle',
                pos_hint={'center_y': 0.5},
            )
            btn._ico = ico
            btn.add_widget(ico)
        lbl = MDLabel(
            text=text,
            bold=True,
            font_size=font_size,
            theme_text_color='Custom',
            text_color=text_color,
            size_hint=(None, None),
            max_lines=1,
            shorten_from='right',
            halign='center',
            valign='middle',
            pos_hint={'center_y': 0.5},
        )
        btn._lbl = lbl
        btn.add_widget(lbl)
        btn.add_widget(MDBoxLayout())

        def _sync_btn_fit(*_):
            if btn.width <= 0:
                return
            pad_x = (btn.padding[0] + btn.padding[2]) if len(btn.padding) >= 4 else (btn.padding[0] * 2)
            ico_w = (ico.width + btn.spacing) if ico is not None else 0
            max_lbl_w = max(dp(10), btn.width - pad_x - ico_w)
            cur_sp = base_sp
            min_sp = max(9.5, base_sp - 4.5)
            lbl.shorten = False
            lbl.text_size = (None, None)
            lbl.font_size = f'{cur_sp}sp'
            lbl.texture_update()
            nat_w, nat_h = lbl.texture_size
            while nat_w > max_lbl_w and cur_sp > min_sp:
                cur_sp = max(min_sp, cur_sp - 0.5)
                lbl.font_size = f'{cur_sp}sp'
                lbl.texture_update()
                nat_w, nat_h = lbl.texture_size
            lbl.height = max(dp(20), nat_h)
            if nat_w > max_lbl_w:
                lbl.width = max_lbl_w
                lbl.text_size = (max_lbl_w, None)
                lbl.shorten = True
            else:
                lbl.width = nat_w
                lbl.text_size = (None, None)
                lbl.shorten = False

        btn.bind(width=_sync_btn_fit)
        lbl.bind(text=_sync_btn_fit)
        Clock.schedule_once(_sync_btn_fit, 0)
        return btn

    def _ui_icon_pill(
        self,
        icon_name: str,
        bg_color,
        icon_color,
        on_release=None,
        size_dp: float = 40,
        radius: float = 10,
        icon_size: str = '20sp',
        border_color=None,
        clickable: bool = False,
    ):
        sz = max(dp(18), dp(size_dp) * 0.55)
        is_interactive = bool(on_release is not None or clickable)

        if not is_interactive:
            from kivy.graphics import Color, Line, RoundedRectangle

            badge = MDFloatLayout(
                size_hint=(None, None),
                size=(dp(size_dp), dp(size_dp)),
                pos_hint={'center_y': 0.5},
            )
            with badge.canvas.before:
                bg_instr = Color(*bg_color)
                bg_rect = RoundedRectangle(pos=badge.pos, size=badge.size, radius=[dp(radius)])
                border_instr = None
                border_line = None
                if border_color is not None:
                    border_instr = Color(*border_color)
                    border_line = Line(
                        rounded_rectangle=(badge.x, badge.y, badge.width, badge.height, dp(radius)),
                        width=1,
                    )

            def _sync_badge(inst, val):
                bg_rect.pos = inst.pos
                bg_rect.size = inst.size
                if border_line is not None:
                    border_line.rounded_rectangle = (inst.x, inst.y, inst.width, inst.height, dp(radius))

            badge.bind(pos=_sync_badge, size=_sync_badge)
            ico = MDIcon(
                icon=icon_name,
                theme_text_color='Custom',
                text_color=icon_color,
                font_size=icon_size,
                size_hint=(None, None),
                size=(sz, sz),
                halign='center',
                valign='middle',
                pos_hint={'center_x': 0.5, 'center_y': 0.5},
            )
            badge._ico = ico
            badge._bg_color_instr = bg_instr
            badge._border_color_instr = border_instr
            badge.add_widget(ico)
            return badge

        btn = MDCard(
            size_hint=(None, None),
            size=(dp(size_dp), dp(size_dp)),
            radius=[radius],
            elevation=0,
            md_bg_color=bg_color,
            ripple_behavior=True,
            pos_hint={'center_y': 0.5},
        )
        if border_color is not None:
            btn.line_color = border_color
            btn.line_width = 1
        if on_release is not None:
            btn.bind(on_release=on_release)
        fl = MDFloatLayout()
        ico = MDIcon(
            icon=icon_name,
            theme_text_color='Custom',
            text_color=icon_color,
            font_size=icon_size,
            size_hint=(None, None),
            size=(sz, sz),
            halign='center',
            valign='middle',
            pos_hint={'center_x': 0.5, 'center_y': 0.5},
        )
        fl.add_widget(ico)
        btn._ico = ico
        btn.add_widget(fl)
        return btn

    def _ui_section_card(
        self,
        bg_color,
        border_color,
        icon_name: str,
        title_text: str,
        icon_color=None,
        right_widget=None,
    ) -> MDCard:
        card = MDCard(
            orientation='vertical',
            radius=[14],
            padding=[dp(12), dp(10)],
            spacing=dp(8),
            elevation=0,
            adaptive_height=True,
            md_bg_color=bg_color,
            line_color=border_color,
            line_width=1,
        )
        ic_c = icon_color or self.theme_cls.primary_color
        hdr = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint_y=None, height=dp(28))
        hdr.add_widget(
            MDIcon(
                icon=icon_name,
                theme_text_color='Custom',
                text_color=ic_c,
                font_size='19sp',
                size_hint=(None, None),
                size=(dp(22), dp(22)),
                pos_hint={'center_y': 0.5},
            )
        )
        hdr.add_widget(
            MDLabel(
                text=title_text,
                bold=True,
                theme_text_color='Custom',
                text_color=ic_c,
                font_style='Subtitle2',
                pos_hint={'center_y': 0.5},
            )
        )
        if right_widget is not None:
            hdr.add_widget(right_widget)
        card.add_widget(hdr)
        card.add_widget(MDSeparator(height=dp(1), color=(0, 0, 0, 0.08)))
        return card

    def _ui_wrap_label(
        self,
        text: str,
        font_style: str = 'Body2',
        halign: str = 'left',
        bold: bool = False,
        theme_color: str = 'Secondary',
        text_color=None,
        min_h: float = 20,
        font_name: str = 'ArabicFont',
        markup: bool = False,
    ) -> MDLabel:
        kw = {
            'text': text,
            'font_style': font_style,
            'halign': halign,
            'bold': bold,
            'theme_text_color': theme_color,
            'size_hint_x': 1,
            'size_hint_y': None,
            'height': dp(min_h),
            'font_name': font_name,
            'markup': markup,
        }
        if text_color is not None:
            kw['text_color'] = text_color
        lbl = MDLabel(**kw)
        lbl.bind(
            width=lambda inst, val: setattr(inst, 'text_size', (max(1, val), None)),
            texture_size=lambda inst, val: setattr(inst, 'height', max(dp(min_h), val[1])),
        )
        return lbl

    def _ui_period_tabs(self, on_filter, on_calendar, include_all_time: bool = False):
        class _PeriodPill(MDCard):
            text = StringProperty('')
            text_color = ColorProperty([0.35, 0.38, 0.45, 1])

            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                self.size_hint_x = 1
                self.size_hint_y = 1
                self.radius = [9]
                self.elevation = 0
                self.ripple_behavior = True
                self.padding = [dp(2), 0]
                self._lbl = MDLabel(
                    text=self.text,
                    bold=True,
                    font_size='11sp',
                    halign='center',
                    valign='middle',
                    max_lines=1,
                    shorten=False,
                    theme_text_color='Custom',
                    text_color=self.text_color,
                )
                self.add_widget(self._lbl)
                self.bind(
                    text=lambda inst, val: setattr(self._lbl, 'text', val),
                    text_color=lambda inst, val: setattr(self._lbl, 'text_color', val),
                )

        tabs_container = MDCard(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(42),
            radius=[12],
            elevation=0,
            md_bg_color=(0.94, 0.95, 0.97, 1),
            line_color=(0.88, 0.90, 0.94, 1),
            line_width=1,
            padding=dp(4),
            spacing=dp(4),
        )
        btns = {
            'auj': _PeriodPill(text='AUJ', on_release=lambda x: on_filter('auj')),
            'hier': _PeriodPill(text='HIE', on_release=lambda x: on_filter('hier')),
            'semaine': _PeriodPill(text='SEM', on_release=lambda x: on_filter('semaine')),
            'mois': _PeriodPill(text='MOI', on_release=lambda x: on_filter('mois')),
        }
        order = ['auj', 'hier', 'semaine', 'mois']
        if include_all_time:
            btns['tout'] = _PeriodPill(text='TOU', on_release=lambda x: on_filter('tout'))
            order.append('tout')
        btns['custom'] = _PeriodPill(text='CAL', on_release=on_calendar)
        order.append('custom')
        for key in order:
            tabs_container.add_widget(btns[key])
        return tabs_container, btns

    def _activate_period_tab(self, btns: dict, active_key: str, cal_label: str = 'CAL'):
        inact_bg, act_bg = (0.94, 0.95, 0.97, 1), (0.09, 0.44, 0.84, 1)
        inact_txt, act_txt = (0.35, 0.38, 0.45, 1), (1, 1, 1, 1)
        for k, b in btns.items():
            is_act = k == active_key
            b.md_bg_color = act_bg if is_act else inact_bg
            b.text_color = act_txt if is_act else inact_txt
        if 'custom' in btns:
            btns['custom'].text = cal_label

    def _ui_filter_menu(self, title: str, options: list, current_code: str, on_select, on_delete_item=None):
        content = MDBoxLayout(
            orientation='vertical',
            spacing=dp(10),
            size_hint_y=None,
            height=min(dp(440), Window.height * 0.72),
            padding=[dp(2), dp(4), dp(2), dp(2)],
        )
        scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
        lst = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(8), padding=[dp(2), dp(4), dp(2), dp(4)])
        dlg_ref = {'dlg': None}

        for opt in options:
            label = opt['label']
            code = opt['code']
            ico_name = opt.get('icon', 'tag-outline')
            ico_col = opt.get('color', (0.45, 0.48, 0.55, 1))
            is_sel = code == current_code

            card = MDCard(
                orientation='horizontal',
                size_hint=(1, None),
                height=dp(48),
                radius=[12],
                elevation=0,
                md_bg_color=(0.90, 0.95, 1, 1) if is_sel else (0.97, 0.98, 0.99, 1),
                line_color=(0.1, 0.45, 0.85, 0.6) if is_sel else (0.89, 0.91, 0.94, 1),
                line_width=1.2 if is_sel else 1,
                padding=[dp(12), 0, dp(8), 0],
                spacing=dp(10),
                ripple_behavior=True,
                on_release=lambda x, c=code: [dlg_ref['dlg'].dismiss() if dlg_ref['dlg'] else None, on_select(c)],
            )
            card.add_widget(
                MDIcon(
                    icon=ico_name,
                    theme_text_color='Custom',
                    text_color=(0.1, 0.45, 0.85, 1) if is_sel else ico_col,
                    font_size='20sp',
                    size_hint=(None, None),
                    size=(dp(22), dp(22)),
                    pos_hint={'center_y': 0.5},
                )
            )
            card.add_widget(
                MDLabel(
                    text=label,
                    font_name='ArabicFont',
                    theme_text_color='Custom',
                    text_color=(0.08, 0.35, 0.72, 1) if is_sel else (0.15, 0.17, 0.22, 1),
                    font_style='Subtitle2',
                    bold=True,
                    halign='left',
                    valign='middle',
                    shorten=True,
                )
            )
            if is_sel:
                card.add_widget(
                    MDIcon(
                        icon='check-circle',
                        theme_text_color='Custom',
                        text_color=(0.1, 0.45, 0.85, 1),
                        font_size='20sp',
                        size_hint=(None, None),
                        size=(dp(22), dp(22)),
                        pos_hint={'center_y': 0.5},
                    )
                )
            if on_delete_item and opt.get('deletable', False):
                card.add_widget(
                    self._ui_icon_pill(
                        'trash-can-outline',
                        (1, 0.93, 0.93, 1),
                        (0.82, 0.14, 0.14, 1),
                        on_release=lambda x, c=code: on_delete_item(c),
                        size_dp=34,
                        icon_size='18sp',
                    )
                )
            lst.add_widget(card)

        scroll.add_widget(lst)
        content.add_widget(scroll)
        content.add_widget(
            self._ui_card_btn(
                'FERMER',
                (0.92, 0.93, 0.95, 1),
                text_color=(0.35, 0.35, 0.4, 1),
                height=44,
                on_release=lambda *a: dlg_ref['dlg'].dismiss() if dlg_ref['dlg'] else None,
            )
        )

        dlg = MDDialog(
            title=title,
            type='custom',
            content_cls=content,
            size_hint=(0.90, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        dlg_ref['dlg'] = dlg
        self._active_filter_dialog = dlg
        self._fit_dialog(dlg)
        dlg.open()
        Clock.schedule_once(lambda dt: setattr(scroll, 'scroll_y', 1.0), 0.05)
        return dlg

    def _ui_confirm_dialog(
        self,
        title: str,
        message: str,
        confirm_text: str = 'CONFIRMER',
        cancel_text: str = 'ANNULER',
        icon: str = 'alert-circle-outline',
        confirm_icon: str = 'check-circle-outline',
        accent_color=(0.82, 0.12, 0.12, 1),
        soft_bg=(1, 0.94, 0.94, 1),
        border_color=(0.94, 0.78, 0.78, 1),
        on_confirm=None,
        markup: bool = False,
    ):
        content = MDBoxLayout(
            orientation='vertical',
            size_hint_y=None,
            adaptive_height=True,
            spacing=dp(12),
            padding=[0, 0, 0, dp(2)],
        )
        badge = self._ui_icon_pill(icon, soft_bg, accent_color, size_dp=56, radius=28, icon_size='28sp')
        badge.pos_hint = {'center_x': 0.5}
        content.add_widget(badge)

        content.add_widget(
            MDLabel(
                text=title,
                halign='center',
                font_style='H6',
                bold=True,
                theme_text_color='Custom',
                text_color=accent_color,
                size_hint_y=None,
                height=dp(28),
            )
        )

        msg_card = MDCard(
            orientation='vertical',
            size_hint=(1, None),
            adaptive_height=True,
            radius=[12],
            elevation=0,
            md_bg_color=soft_bg,
            line_color=border_color,
            line_width=1,
            padding=[dp(14), dp(10)],
        )
        msg_card.add_widget(
            self._ui_wrap_label(
                message,
                font_style='Body2',
                halign='center',
                bold=True,
                theme_color='Custom',
                text_color=(0.22, 0.16, 0.16, 1),
                min_h=22,
                markup=markup,
            )
        )
        content.add_widget(msg_card)

        dlg_ref = {'dlg': None}

        def _confirm_cb(*args):
            if dlg_ref['dlg']:
                dlg_ref['dlg'].dismiss()
            if on_confirm:
                on_confirm()

        btns = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint=(1, None), height=dp(48))
        btns.add_widget(
            self._ui_card_btn(
                cancel_text,
                (0.92, 0.93, 0.95, 1),
                text_color=(0.35, 0.35, 0.4, 1),
                size_hint_x=0.42,
                on_release=lambda x: dlg_ref['dlg'].dismiss() if dlg_ref['dlg'] else None,
            )
        )
        btns.add_widget(
            self._ui_card_btn(
                confirm_text,
                accent_color,
                text_color=(1, 1, 1, 1),
                icon=confirm_icon,
                size_hint_x=0.58,
                elevation=1,
                on_release=_confirm_cb,
            )
        )
        content.add_widget(btns)

        dlg = MDDialog(
            title='',
            type='custom',
            content_cls=content,
            size_hint=(0.90, None),
            radius=[20, 20, 20, 20],
            buttons=[],
        )
        dlg_ref['dlg'] = dlg
        dlg.open()
        return dlg

    def _ui_info_dialog(
        self,
        title: str,
        message: str,
        button_text: str = 'COMPRIS',
        icon: str = 'alert-circle-outline',
        accent_color=(0.82, 0.12, 0.12, 1),
        soft_bg=(1, 0.94, 0.94, 1),
        border_color=(0.94, 0.78, 0.78, 1),
        markup: bool = True,
        on_dismiss=None,
    ):
        content = MDBoxLayout(
            orientation='vertical',
            size_hint_y=None,
            adaptive_height=True,
            spacing=dp(12),
            padding=[0, 0, 0, dp(2)],
        )
        badge = self._ui_icon_pill(icon, soft_bg, accent_color, size_dp=56, radius=28, icon_size='28sp')
        badge.pos_hint = {'center_x': 0.5}
        content.add_widget(badge)

        content.add_widget(
            MDLabel(
                text=title,
                halign='center',
                font_style='H6',
                bold=True,
                theme_text_color='Custom',
                text_color=accent_color,
                size_hint_y=None,
                height=dp(28),
            )
        )

        msg_card = MDCard(
            orientation='vertical',
            size_hint=(1, None),
            adaptive_height=True,
            radius=[12],
            elevation=0,
            md_bg_color=soft_bg,
            line_color=border_color,
            line_width=1,
            padding=[dp(14), dp(12)],
        )
        msg_card.add_widget(
            self._ui_wrap_label(
                message,
                font_style='Body2',
                halign='center',
                bold=True,
                theme_color='Custom',
                text_color=(0.22, 0.14, 0.14, 1),
                min_h=22,
                markup=markup,
            )
        )
        content.add_widget(msg_card)

        dlg_ref = {'dlg': None}

        def _close(*_):
            if dlg_ref['dlg']:
                dlg_ref['dlg'].dismiss()

        content.add_widget(
            self._ui_card_btn(
                button_text,
                accent_color,
                icon='check-circle-outline',
                font_size='15sp',
                elevation=1,
                on_release=_close,
            )
        )

        dlg = MDDialog(
            title='',
            type='custom',
            content_cls=content,
            size_hint=(0.90, None),
            radius=[20, 20, 20, 20],
            buttons=[],
        )
        dlg_ref['dlg'] = dlg
        if on_dismiss:
            dlg.bind(on_dismiss=on_dismiss)
        dlg.open()
        return dlg

    def _create_modern_header(self, title: str, on_back, mode_icon: str = 'cart', on_right=None):
        class _ModernHeaderBar(MDCard):
            title = StringProperty('')
            subtitle = StringProperty('')
            mode_icon = StringProperty('cart')

            def __init__(self, back_cb, right_cb, **kwargs):
                super().__init__(**kwargs)
                self.orientation = 'horizontal'
                self.size_hint = (1, None)
                self.height = dp(64)
                self.radius = [0, 0, 20, 20]
                self.elevation = 3
                self.padding = [dp(12), dp(8), dp(12), dp(8)]
                self.spacing = dp(12)

                btn_back = MDCard(
                    size_hint=(None, None),
                    size=(dp(40), dp(40)),
                    radius=[20],
                    elevation=0,
                    md_bg_color=(1, 1, 1, 0.18),
                    line_color=(1, 1, 1, 0.25),
                    line_width=1,
                    ripple_behavior=True,
                    pos_hint={'center_y': 0.5},
                    on_release=back_cb,
                )
                back_fl = MDFloatLayout()
                back_fl.add_widget(
                    MDIcon(
                        icon='arrow-left',
                        font_size='22sp',
                        size_hint=(None, None),
                        size=(dp(24), dp(24)),
                        halign='center',
                        valign='middle',
                        pos_hint={'center_x': 0.5, 'center_y': 0.5},
                        theme_text_color='Custom',
                        text_color=(1, 1, 1, 1),
                    )
                )
                btn_back.add_widget(back_fl)
                self.add_widget(btn_back)

                center_box = MDBoxLayout(
                    orientation='vertical',
                    size_hint_x=1,
                    adaptive_height=True,
                    spacing=dp(2),
                    pos_hint={'center_y': 0.5},
                )
                self._lbl_title = MDLabel(
                    text=self.title,
                    bold=True,
                    font_size='18sp',
                    theme_text_color='Custom',
                    text_color=(1, 1, 1, 1),
                    halign='left',
                    shorten=True,
                    shorten_from='right',
                    size_hint_y=None,
                    height=dp(24),
                )
                self._lbl_sub = MDLabel(
                    text=self.subtitle,
                    bold=True,
                    font_size='12sp',
                    font_name='ArabicFont',
                    theme_text_color='Custom',
                    text_color=(1, 1, 1, 0.9),
                    halign='left',
                    shorten=True,
                    shorten_from='right',
                    size_hint_y=None,
                    height=0,
                    opacity=0,
                )
                center_box.add_widget(self._lbl_title)
                center_box.add_widget(self._lbl_sub)
                self.add_widget(center_box)

                btn_right = MDCard(
                    size_hint=(None, None),
                    size=(dp(40), dp(40)),
                    radius=[20],
                    elevation=0,
                    md_bg_color=(1, 1, 1, 0.18),
                    line_color=(1, 1, 1, 0.25 if right_cb else 0.12),
                    line_width=1,
                    ripple_behavior=bool(right_cb),
                    pos_hint={'center_y': 0.5},
                )
                if right_cb:
                    btn_right.bind(on_release=right_cb)
                right_fl = MDFloatLayout()
                self._right_ico = MDIcon(
                    icon=self.mode_icon,
                    font_size='21sp',
                    size_hint=(None, None),
                    size=(dp(24), dp(24)),
                    halign='center',
                    valign='middle',
                    pos_hint={'center_x': 0.5, 'center_y': 0.5},
                    theme_text_color='Custom',
                    text_color=(1, 1, 1, 1),
                )
                right_fl.add_widget(self._right_ico)
                btn_right.add_widget(right_fl)
                self.add_widget(btn_right)

                def _on_sub(inst, val):
                    self._lbl_sub.text = val
                    has_s = bool(str(val or '').strip())
                    self._lbl_sub.height = dp(16) if has_s else 0
                    self._lbl_sub.opacity = 1 if has_s else 0

                self.bind(
                    title=lambda inst, val: setattr(self._lbl_title, 'text', val),
                    subtitle=_on_sub,
                    mode_icon=lambda inst, val: setattr(self._right_ico, 'icon', val),
                )

        return _ModernHeaderBar(
            back_cb=on_back,
            right_cb=on_right,
            title=title,
            mode_icon=mode_icon,
            md_bg_color=(0.09, 0.44, 0.84, 1),
        )

    def _preserve_rv_scroll_on_append(self, rv, new_data: list, reset: bool):
        if not rv:
            return

        rv._scroll_gen = getattr(rv, '_scroll_gen', 0) + 1
        gen = rv._scroll_gen
        lm = getattr(rv, 'layout_manager', None)

        prev_h_cb = getattr(rv, '_pending_h_cb', None)
        if prev_h_cb and lm:
            try:
                lm.unbind(height=prev_h_cb)
            except Exception:
                pass
            rv._pending_h_cb = None

        def _get_pad_y(layout_mgr) -> float:
            if not layout_mgr:
                return 0.0
            pad = list(getattr(layout_mgr, 'padding', None) or [0, 0, 0, 0])
            if len(pad) >= 4:
                return float(pad[1]) + float(pad[3])
            if len(pad) >= 2:
                return float(pad[1]) * 2.0
            if len(pad) == 1:
                return float(pad[0]) * 2.0
            return 0.0

        if reset:
            rv._restoring_scroll = True
            rv.data = new_data
            rv.refresh_from_data()
            rv.scroll_y = 1.0

            def _compute_scrollable_h() -> float:
                if lm is None or rv.height <= 0:
                    return 0.0
                c_h = max(float(getattr(lm, 'height', 0) or 0), float(getattr(lm, 'minimum_height', 0) or 0))
                if c_h <= 0 and new_data:
                    item_h = float(lm.default_size[1] or dp(88))
                    sp = float(lm.spacing or 0)
                    c_h = _get_pad_y(lm) + len(new_data) * item_h + max(0, len(new_data) - 1) * sp
                return max(0.0, c_h - float(rv.height))

            def _apply_top(*_):
                if getattr(rv, '_scroll_gen', 0) != gen:
                    return
                scrollable_h = _compute_scrollable_h()
                eff = getattr(rv, 'effect_y', None)
                if eff is not None:
                    eff.velocity = 0.0
                    if hasattr(eff, 'overscroll'):
                        eff.overscroll = 0.0
                    eff.min = -scrollable_h
                    eff.max = 0.0
                    eff.value = -scrollable_h
                rv.scroll_y = 1.0
                if hasattr(rv, 'refresh_from_viewport'):
                    rv.refresh_from_viewport()

            def _release_top(*_):
                if getattr(rv, '_scroll_gen', 0) != gen:
                    return
                _apply_top()
                rv._restoring_scroll = False
                rv.loading_lock = False

            Clock.schedule_once(_apply_top, 0)
            Clock.schedule_once(_release_top, 0.06)
            return

        if not new_data:
            rv.loading_lock = False
            return

        old_count = len(rv.data)
        old_sy = max(0.0, min(1.0, float(rv.scroll_y)))
        vp_h = max(1.0, float(rv.height))
        if lm:
            item_h = float(lm.default_size[1] or dp(88))
            sp = float(lm.spacing or 0)
            pad_y = _get_pad_y(lm)
        else:
            item_h, sp, pad_y = float(dp(88)), float(dp(8)), 0.0

        def _calc_h(n: int) -> float:
            if n <= 0:
                return pad_y
            return pad_y + n * item_h + max(0, n - 1) * sp

        old_h = float(lm.height) if (lm and getattr(lm, 'height', 0) > 0) else _calc_h(old_count)
        dist_from_top = (1.0 - old_sy) * max(0.0, old_h - vp_h)

        rv._restoring_scroll = True

        def _apply_exact_scroll(*_):
            if getattr(rv, '_scroll_gen', 0) != gen:
                return
            cur_vp_h = max(1.0, float(rv.height))
            cur_lm = getattr(rv, 'layout_manager', None)
            lm_h = float(getattr(cur_lm, 'height', 0) or 0) if cur_lm else 0.0
            actual_h = lm_h if lm_h > old_h else est_new_h
            eff = getattr(rv, 'effect_y', None)
            if actual_h <= cur_vp_h:
                target_sy = 1.0
                if eff is not None:
                    eff.min = 0.0
                    eff.max = 0.0
                    eff.value = 0.0
                    eff.velocity = 0.0
                    if hasattr(eff, 'overscroll'):
                        eff.overscroll = 0.0
            else:
                scrollable_h = max(1.0, actual_h - cur_vp_h)
                clamped_dist = max(0.0, min(scrollable_h, dist_from_top))
                target_sy = max(0.0, min(1.0, 1.0 - (clamped_dist / scrollable_h)))
                target_eff = -target_sy * scrollable_h
                if eff is not None:
                    if hasattr(eff, 'overscroll'):
                        eff.overscroll = 0.0
                    if old_sy <= 0.01:
                        eff.velocity = 0.0
                    eff.min = -scrollable_h
                    eff.max = 0.0
                    eff.value = target_eff
            if lm_h >= actual_h - 1.0 or actual_h <= cur_vp_h:
                rv.scroll_y = target_sy

        def _on_lm_height(inst, val):
            if getattr(rv, '_scroll_gen', 0) != gen:
                try:
                    inst.unbind(height=_on_lm_height)
                except Exception:
                    pass
                return
            if float(val or 0) > old_h:
                _apply_exact_scroll()

        if lm is not None:
            rv._pending_h_cb = _on_lm_height
            lm.bind(height=_on_lm_height)

        rv.data.extend(new_data)
        est_new_h = _calc_h(len(rv.data))
        rv.refresh_from_data()

        def _release_scroll_lock(*_):
            if getattr(rv, '_scroll_gen', 0) != gen:
                return
            if lm is not None and getattr(rv, '_pending_h_cb', None) is _on_lm_height:
                try:
                    lm.unbind(height=_on_lm_height)
                except Exception:
                    pass
                rv._pending_h_cb = None
            _apply_exact_scroll()
            rv._restoring_scroll = False
            rv.loading_lock = False

        Clock.schedule_once(_apply_exact_scroll, 0)
        Clock.schedule_once(_release_scroll_lock, 0.04)

    def build(self):
        Builder.load_string(KV_BUILDER)
        self.title = APP_NAME
        self.theme_cls.primary_palette = 'Blue'
        self.theme_cls.accent_palette = 'Amber'
        self.theme_cls.theme_style = 'Light'
        for style_key, spec in (
            ('H4', ['ArabicFont', 34, False, 0.25]),
            ('H5', ['ArabicFont', 24, False, 0]),
            ('H6', ['ArabicFont', 20, False, 0.15]),
            ('Subtitle1', ['ArabicFont', 16, False, 0.15]),
            ('Subtitle2', ['ArabicFont', 14, False, 0.1]),
            ('Body1', ['ArabicFont', 16, False, 0.5]),
            ('Body2', ['ArabicFont', 14, False, 0.25]),
            ('Button', ['ArabicFont', 14, True, 1.25]),
            ('Caption', ['ArabicFont', 12, False, 0.4]),
        ):
            self.theme_cls.font_styles[style_key] = spec

        self.data_dir = self.user_data_dir
        self.deep_clean_old_caches()

        self.offline_store = load_safe_store(self.data_dir, 'stock_pending_orders.json')
        self.cache_store = load_safe_store(self.data_dir, 'stock_cache.json')
        self.store = load_safe_store(self.data_dir, 'app_settings.json')
        self.gps_store = load_safe_store(self.data_dir, 'gps_logs.json')
        self.cleanup_old_gps_logs()

        if not self.store.exists('printer_config'):
            self.store.put('printer_config', name='', mac='', auto=True, auto_server=False)
        if not self.store.exists('gps_config'):
            self.store.put('gps_config', enabled=True)

        if self.store.exists('print_header'):
            self.allow_negative_stock = bool(self.store.get('print_header').get('allow_negative_stock', False))

        if self.store.exists('config'):
            conf = self.store.get('config')
            self.local_server_ip = conf.get('ip', '192.168.1.100')
            self.external_server_ip = conf.get('ext_ip', '')
            self.is_seller_mode = conf.get('seller_mode', False)
            self.active_server_ip = self.local_server_ip

        self.root_box = MDBoxLayout(orientation='vertical')
        self.sm = MDScreenManager()
        self.sm.add_widget(self._build_login_screen())
        self.sm.add_widget(self._build_dashboard_screen())
        self.sm.add_widget(self._build_products_screen())
        self.sm.add_widget(self._build_cart_screen())
        self.root_box.add_widget(self.sm)

        self.status_bar_bg = MDCard(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(40),
            radius=[0],
            md_bg_color=(0.14, 0.16, 0.20, 1),
            line_color=(0.24, 0.27, 0.33, 1),
            line_width=1,
            elevation=0,
            padding=[dp(12), dp(6), dp(12), dp(6)],
            spacing=0,
        )
        self._status_spacer_l = MDBoxLayout(size_hint_x=1)
        self._status_inner_box = MDBoxLayout(
            orientation='horizontal',
            size_hint=(None, None),
            height=dp(24),
            spacing=dp(8),
            pos_hint={'center_y': 0.5},
        )
        self.status_bar_icon = MDIcon(
            icon='wifi-sync',
            theme_text_color='Custom',
            text_color=(0.75, 0.85, 0.98, 1),
            font_size='17sp',
            size_hint=(None, None),
            size=(dp(18), dp(18)),
            pos_hint={'center_y': 0.5},
        )
        self.status_bar_label = MDLabel(
            text='Initialisation...',
            halign='center',
            valign='middle',
            theme_text_color='Custom',
            text_color=(1, 1, 1, 1),
            font_name='ArabicFont',
            font_size='12sp',
            bold=True,
            size_hint=(None, None),
            height=dp(24),
            shorten=False,
            max_lines=0,
            pos_hint={'center_y': 0.5},
        )
        self._status_spacer_r = MDBoxLayout(size_hint_x=1)
        self._status_inner_box.add_widget(self.status_bar_icon)
        self._status_inner_box.add_widget(self.status_bar_label)
        self.status_bar_bg.add_widget(self._status_spacer_l)
        self.status_bar_bg.add_widget(self._status_inner_box)
        self.status_bar_bg.add_widget(self._status_spacer_r)
        self.status_bar_bg.bind(width=self._sync_status_bar_fit)
        self.status_bar_label.bind(text=self._sync_status_bar_fit)
        Clock.schedule_once(self._sync_status_bar_fit, 0)
        self.root_box.add_widget(self.status_bar_bg)

        self.init_servers_config()
        self.apply_active_server()
        self._heartbeat_event = Clock.schedule_interval(self.check_server_heartbeat, 5)
        return self.root_box

    def on_start(self):
        self._patch_kivy_async_image()
        Window.bind(on_keyboard=self.on_keyboard)
        self.image_cache_dir = os.path.join(self.user_data_dir, 'img_cache')
        os.makedirs(self.image_cache_dir, exist_ok=True)
        if platform == 'android':
            self.request_android_permissions()
            try:
                self.tone_gen = ToneGenerator(3, 100)
            except Exception:
                self.tone_gen = None
            Clock.schedule_once(lambda dt: self.start_gps_service(ask_permission=False), 0.8)
        keep_on = True
        if self.store.exists('screen_config'):
            keep_on = self.store.get('screen_config').get('keep_on', True)
        Clock.schedule_once(lambda dt: self.set_screen_keep_alive(keep_on), 1)
        Clock.schedule_once(self._deferred_start, 0.5)

    def _patch_kivy_async_image(self):
        try:
            from kivy.uix.image import AsyncImage

            if getattr(AsyncImage, '_magpro_safe_patched', False):
                return

            orig_on_source_load = AsyncImage._on_source_load
            orig_on_source_error = AsyncImage._on_source_error
            orig_texture_update = AsyncImage.texture_update

            def _on_source_load(img_self, *largs):
                core = getattr(img_self, '_coreimage', None)
                if core is None:
                    return
                if largs and hasattr(largs[0], 'image') and largs[0] is not core:
                    try:
                        largs[0].unbind(
                            on_load=img_self._on_source_load,
                            on_error=img_self._on_source_error,
                        )
                    except Exception:
                        pass
                    return
                if getattr(core, 'image', None) is None:
                    return
                return orig_on_source_load(img_self, *largs)

            def _on_source_error(img_self, *largs):
                core = getattr(img_self, '_coreimage', None)
                if core is None:
                    return
                if largs and hasattr(largs[0], 'image') and largs[0] is not core:
                    try:
                        largs[0].unbind(
                            on_load=img_self._on_source_load,
                            on_error=img_self._on_source_error,
                        )
                    except Exception:
                        pass
                    return
                return orig_on_source_error(img_self, *largs)

            def texture_update(img_self, *largs):
                core = getattr(img_self, '_coreimage', None)
                src = getattr(img_self, 'source', '')
                if core is not None and (not src or getattr(core, 'filename', src) != src):
                    try:
                        core.unbind(
                            on_load=img_self._on_source_load,
                            on_error=img_self._on_source_error,
                        )
                    except Exception:
                        pass
                    if not src:
                        img_self._coreimage = None
                return orig_texture_update(img_self, *largs)

            AsyncImage._on_source_load = _on_source_load
            AsyncImage._on_source_error = _on_source_error
            AsyncImage.texture_update = texture_update
            AsyncImage._magpro_safe_patched = True
        except Exception:
            pass

    def on_pause(self):
        return True

    def on_resume(self):
        if platform == 'android':
            keep_on = True
            if self.store and self.store.exists('screen_config'):
                keep_on = self.store.get('screen_config').get('keep_on', True)
            self.set_screen_keep_alive(keep_on)
            self.start_gps_service()
            self.sync_gps_data()
        return True

    def on_stop(self):
        self.stop_gps_service()

    def _deferred_start(self, dt):
        status, days_left = self.check_license_validity()
        if status in ('EXPIRED', 'TAMPERED'):
            self.show_activation_dialog(trial_expired=True)
        elif status == 'TRIAL':
            self.show_activation_dialog(trial_expired=False, days_left=days_left)
        elif status == 'ACTIVATED':
            self.continue_trial(None)

    def continue_trial(self, dialog_ref):
        if dialog_ref:
            dialog_ref.dismiss()
        self.activation_dialog_ref = None
        self._activation_trial_expired = False
        self.cleanup_old_synced_data()
        self._auto_login_check(0)
        self.check_and_load_stats()
        self.update_dashboard_layout()
        self.start_auto_refresh()

    def set_screen_keep_alive(self, active: bool):
        self.store.put('screen_config', keep_on=active)
        if platform == 'android':
            from android.runnable import run_on_ui_thread

            @run_on_ui_thread
            def _update_flag(keep_on):
                try:
                    activity = PythonActivity.mActivity
                    window = activity.getWindow()
                    if keep_on:
                        window.addFlags(128)
                    else:
                        window.clearFlags(128)
                except Exception:
                    pass

            _update_flag(active)

    def request_android_permissions(self):
        if platform != 'android':
            return
        try:
            version_cls = autoclass('android.os.Build$VERSION')
            perms = [
                Permission.BLUETOOTH,
                Permission.BLUETOOTH_ADMIN,
                Permission.ACCESS_COARSE_LOCATION,
                Permission.ACCESS_FINE_LOCATION,
                Permission.INTERNET,
                Permission.CAMERA,
            ]
            if version_cls.SDK_INT <= 32:
                perms.extend([Permission.READ_EXTERNAL_STORAGE, Permission.WRITE_EXTERNAL_STORAGE])
            if version_cls.SDK_INT >= 31:
                perms.extend([
                    'android.permission.BLUETOOTH_CONNECT',
                    'android.permission.BLUETOOTH_SCAN',
                ])
            request_permissions(perms, lambda p, r: None)
        except Exception:
            pass

    def deep_clean_old_caches(self):
        try:
            now = time.time()
            cache_ttl_seconds = 30 * 86400
            threshold = now - cache_ttl_seconds
            for fname in ('stock_cache.json', 'remote_stores_cache.json', 'local_stats.json'):
                fpath = os.path.join(self.data_dir, fname)
                if os.path.exists(fpath) and os.path.getmtime(fpath) < threshold:
                    try:
                        os.remove(fpath)
                    except Exception:
                        pass
            img_dir = os.path.join(self.data_dir, 'img_cache')
            if os.path.exists(img_dir):
                for img_file in os.listdir(img_dir):
                    img_path = os.path.join(img_dir, img_file)
                    if os.path.isfile(img_path) and (
                        img_file.endswith('.tmp') or os.path.getmtime(img_path) < threshold
                    ):
                        try:
                            os.remove(img_path)
                        except Exception:
                            pass
        except Exception:
            pass

    def cleanup_old_synced_data(self):
        try:
            now = time.time()
            retention = 172800
            for key in list(self.offline_store.keys()):
                item = self.offline_store.get(key)
                if item.get('synced', False) and (now - item.get('sync_timestamp', 0) > retention):
                    self.offline_store.delete(key)
        except Exception:
            pass

    def play_sound(self, sound_type: str):
        if platform == 'android' and getattr(self, 'tone_gen', None):
            try:
                if sound_type == 'success':
                    self.tone_gen.startTone(24, 150)
                elif sound_type == 'error':
                    self.tone_gen.startTone(97, 300)
                elif sound_type == 'duplicate':
                    self.tone_gen.startTone(29, 150)
            except Exception:
                pass

    def get_device_id(self) -> str:
        if platform == 'android':
            try:
                resolver = PythonActivity.mActivity.getContentResolver()
                secure = autoclass('android.provider.Settings$Secure')
                android_id = secure.getString(resolver, secure.ANDROID_ID)
                return str(android_id) if android_id else 'ANDROID_UNKNOWN'
            except Exception:
                return 'ANDROID_ERR_ID'
        if platform == 'win':
            return 'PC_DEBUG_ID_12345'
        return 'UNKNOWN_DEVICE_ID'

    def _get_hidden_sys_file(self) -> str:
        if platform == 'android':
            try:
                env = autoclass('android.os.Environment')
                pub_dir = env.getExternalStoragePublicDirectory(env.DIRECTORY_DOCUMENTS).getAbsolutePath()
                return os.path.join(pub_dir, '.magpro_vendeur_sys.dat')
            except Exception:
                return os.path.join(self.user_data_dir, '.magpro_vendeur_sys.dat')
        return os.path.join(os.path.expanduser('~'), '.magpro_vendeur_sys.dat')

    def load_persistent_data(self) -> dict:
        path = self._get_hidden_sys_file()
        if os.path.exists(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                pass
        return {'trial_start': None, 'attempts': 0}

    def save_persistent_data(self, data: dict):
        path = self._get_hidden_sys_file()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f)
        except Exception:
            pass

    def check_license_validity(self) -> tuple:
        try:
            stored_key = self.store.get('license').get('activ_key') if self.store.exists('license') else None
            device_id = self.get_device_id()
            expected_key = hashlib.sha256(f'magpro_mobile_v6_{device_id}_secure_key'.encode()).hexdigest()
            if stored_key and stored_key == expected_key:
                return 'ACTIVATED', 0

            now = datetime.now()
            p_data = self.load_persistent_data()
            install_date_str = p_data.get('trial_start')
            if not install_date_str:
                install_date_str = now.strftime('%Y-%m-%d %H:%M:%S')
                p_data['trial_start'] = install_date_str
                self.save_persistent_data(p_data)
            try:
                install_date = datetime.strptime(install_date_str, '%Y-%m-%d %H:%M:%S')
            except Exception:
                install_date = now

            days_used = (now - install_date).days
            if days_used < 0:
                return 'TAMPERED', 0
            if days_used <= 7:
                return 'TRIAL', 7 - days_used
            return 'EXPIRED', 0
        except Exception:
            return 'EXPIRED', 0

    def validate_activation(self, key_input: str, dialog_ref):
        device_id = self.get_device_id()
        expected_key = hashlib.sha256(f'magpro_mobile_v6_{device_id}_secure_key'.encode()).hexdigest()
        if str(key_input or '').strip().lower() == expected_key:
            self.store.put('license', activ_key=expected_key)
            self.notify('Activation réussie ! Bienvenue.', 'success')
            if dialog_ref:
                dialog_ref.dismiss()
            self.activation_dialog_ref = None
            self._activation_trial_expired = False
            Clock.schedule_once(self._deferred_start, 0.5)
        else:
            self.notify('Clé invalide. Veuillez vérifier.', 'error')

    def show_activation_dialog(self, trial_expired: bool = True, days_left: int = 0):
        self._activation_trial_expired = bool(trial_expired)
        device_id = self.get_device_id()

        wrapper = MDBoxLayout(
            orientation='vertical',
            size_hint_y=None,
            height=min(dp(560), Window.height * 0.84),
            padding=0,
        )
        scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
        content = MDBoxLayout(
            orientation='vertical',
            spacing=dp(11),
            size_hint_y=None,
            adaptive_height=True,
            padding=[0, dp(2), 0, dp(4)],
        )

        icon_name = 'shield-lock' if trial_expired else 'shield-check'
        icon_col = (0.82, 0.12, 0.12, 1) if trial_expired else (0.09, 0.44, 0.84, 1)
        badge_bg = (1, 0.92, 0.92, 1) if trial_expired else (0.90, 0.95, 1, 1)

        badge = self._ui_icon_pill(icon_name, badge_bg, icon_col, size_dp=66, radius=33, icon_size='34sp')
        badge.pos_hint = {'center_x': 0.5}
        content.add_widget(badge)

        if trial_expired:
            t_txt = "Période d'essai terminée"
            s_txt = "L'application est verrouillée.\nVeuillez saisir votre clé d'activation pour continuer."
            t_col = (0.80, 0.12, 0.12, 1)
        else:
            t_txt = f"Essai : {days_left} jour(s) restant(s)"
            s_txt = "Profitez de votre essai gratuit ou activez l'application dès maintenant."
            t_col = (0.09, 0.44, 0.84, 1)

        hdr_box = MDBoxLayout(orientation='vertical', spacing=dp(4), adaptive_height=True)
        hdr_box.add_widget(MDLabel(text=t_txt, halign='center', font_style='H6', bold=True, theme_text_color='Custom', text_color=t_col, adaptive_height=True))
        hdr_box.add_widget(MDLabel(text=s_txt, halign='center', font_style='Caption', theme_text_color='Secondary', adaptive_height=True))
        content.add_widget(hdr_box)

        id_card = MDCard(
            orientation='vertical',
            radius=[12],
            padding=[dp(12), dp(10)],
            md_bg_color=(0.95, 0.97, 1, 1),
            line_color=(0.82, 0.88, 0.96, 1),
            line_width=1,
            elevation=0,
            size_hint_y=None,
            adaptive_height=True,
            spacing=dp(4),
        )
        id_card.add_widget(MDLabel(text="ID de l'appareil :", halign='left', font_style='Caption', bold=True, theme_text_color='Secondary', adaptive_height=True))
        id_row = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint_y=None, height=dp(40))
        id_row.add_widget(MDTextField(text=device_id, readonly=True, font_size='15sp', mode='line', active_line=False, line_color_normal=(0, 0, 0, 0), size_hint_x=1, pos_hint={'center_y': 0.5}))
        id_row.add_widget(
            self._ui_icon_pill(
                'content-copy',
                (0.86, 0.92, 1, 1),
                (0.09, 0.44, 0.84, 1),
                on_release=lambda x: self.copy_to_clipboard(device_id),
                size_dp=38,
                icon_size='19sp',
            )
        )
        id_card.add_widget(id_row)
        content.add_widget(id_card)

        key_card = MDCard(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(58),
            radius=[12],
            elevation=0,
            md_bg_color=(0.97, 0.98, 0.99, 1),
            line_color=(0.86, 0.88, 0.93, 1),
            line_width=1,
            padding=[dp(12), 0, dp(8), 0],
            spacing=dp(8),
        )
        self.field_key = NoMenuTextField(
            hint_text='Saisir la clé de licence',
            mode='line',
            line_color_normal=(0, 0, 0, 0),
            line_color_focus=(0, 0, 0, 0),
            size_hint_x=1,
            pos_hint={'center_y': 0.5},
        )
        key_card.add_widget(self.field_key)
        key_card.add_widget(
            self._ui_icon_pill(
                'content-paste',
                (0.91, 0.95, 1, 1),
                (0.09, 0.44, 0.84, 1),
                on_release=lambda x: setattr(self.field_key, 'text', Clipboard.paste()),
                size_dp=38,
                icon_size='19sp',
            )
        )
        content.add_widget(key_card)

        content.add_widget(
            self._ui_card_btn(
                "ACTIVER L'APPLICATION",
                (0.0, 0.62, 0.25, 1),
                icon='check-decagram',
                height=50,
                font_size='15sp',
                elevation=1,
                on_release=lambda x: self.validate_activation(self.field_key.text, self.activation_dialog_ref),
            )
        )

        class _OnlineActCard(MDCard):
            text = StringProperty("Demander l'activation en ligne")
            icon = StringProperty('earth')

            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                self.orientation = 'horizontal'
                self.size_hint = (1, None)
                self.height = dp(48)
                self.radius = [12]
                self.elevation = 0
                self.md_bg_color = (0.09, 0.44, 0.84, 1)
                self.ripple_behavior = True
                self.spacing = dp(8)
                self.padding = [dp(10), 0]

                self._ico = MDIcon(icon=self.icon, theme_text_color='Custom', text_color=(1, 1, 1, 1), font_size='20sp', size_hint_x=None, width=dp(22), pos_hint={'center_y': 0.5})
                self._lbl = MDLabel(text=self.text, bold=True, font_size='14sp', theme_text_color='Custom', text_color=(1, 1, 1, 1), adaptive_width=True, shorten=True, pos_hint={'center_y': 0.5})
                self.add_widget(MDBoxLayout())
                self.add_widget(self._ico)
                self.add_widget(self._lbl)
                self.add_widget(MDBoxLayout())
                self.bind(
                    text=lambda inst, val: setattr(self._lbl, 'text', val),
                    icon=lambda inst, val: setattr(self._ico, 'icon', val),
                    disabled=lambda inst, val: setattr(self, 'opacity', 0.65 if val else 1.0),
                )

        self.online_act_btn = _OnlineActCard(on_release=self.request_online_activation_mobile)
        content.add_widget(self.online_act_btn)

        if not trial_expired:
            content.add_widget(
                self._ui_card_btn(
                    "Continuer l'essai gratuit",
                    (0.92, 0.94, 0.97, 1),
                    text_color=(0.09, 0.44, 0.84, 1),
                    height=44,
                    font_size='13.5sp',
                    on_release=lambda x: self.continue_trial(self.activation_dialog_ref),
                )
            )

        scroll.add_widget(content)
        wrapper.add_widget(scroll)

        self.activation_dialog_ref = MDDialog(
            title='',
            type='custom',
            content_cls=wrapper,
            size_hint=(0.94, None),
            auto_dismiss=False,
            radius=[20, 20, 20, 20],
            buttons=[],
        )
        self._fit_dialog(self.activation_dialog_ref, top_pad=14, side_pad=14, bottom_pad=14, spacer_top=0)
        self.activation_dialog_ref.open()

    def request_online_activation_mobile(self, instance=None):
        if self.online_act_btn.disabled:
            return
        bot_token = 'GITHUB_SECRET_TELEGRAM_BOT_TOKEN'
        master_admin_id = 'GITHUB_SECRET_TELEGRAM_ADMIN_ID'
        if 'GITHUB_SECRET' in bot_token or 'GITHUB_SECRET' in master_admin_id:
            self.notify("L'activation en ligne n'est pas configurée dans cette version.", 'info')
            return
        p_data = self.load_persistent_data()
        attempts = p_data.get('attempts', 0)
        if attempts >= 5:
            self.notify('Limite atteinte (5). Fonctionnalité bloquée.', 'error')
            self.online_act_btn.text = 'Bloqué définitivement'
            self.online_act_btn.icon = 'cancel'
            self.online_act_btn.disabled = True
            return
        p_data['attempts'] = attempts + 1
        self.save_persistent_data(p_data)
        self.online_act_btn.text = 'Vérification...'
        self.online_act_btn.icon = 'sync'
        self.online_act_btn.disabled = True
        threading.Thread(target=self._online_activation_worker_mobile, daemon=True).start()

    def _online_activation_worker_mobile(self):
        bot_token = 'GITHUB_SECRET_TELEGRAM_BOT_TOKEN'
        master_admin_id = 'GITHUB_SECRET_TELEGRAM_ADMIN_ID'
        device_id = self.get_device_id()

        def _reset_btn(msg, msg_type='error'):
            self.notify(msg, msg_type)
            if hasattr(self, 'online_act_btn'):
                self.online_act_btn.text = "Demander l'activation en ligne"
                self.online_act_btn.icon = 'earth'
                self.online_act_btn.disabled = False

        try:
            requests.get('https://api.telegram.org', timeout=5)
        except Exception:
            Clock.schedule_once(lambda dt: _reset_btn('Pas de connexion Internet.'), 0)
            return

        Clock.schedule_once(lambda dt: setattr(self.online_act_btn, 'text', 'Envoi de la demande...'), 0)
        msg = (
            f"📱 *Demande d'activation - {APP_NAME}*\n\n"
            f"🏷 *Version :* `v{APP_VERSION}`\n"
            f"💻 *ID Appareil :* `{device_id}`"
        )
        reply_markup = {
            'inline_keyboard': [
                [{'text': '✅ Activer', 'callback_data': f'ACT_OK|VEND|{device_id}'}],
                [{'text': '❌ Refuser', 'callback_data': f'ACT_NO|VEND|{device_id}'}],
            ]
        }
        try:
            requests.post(
                f'https://api.telegram.org/bot{bot_token}/sendMessage',
                json={'chat_id': master_admin_id, 'text': msg, 'parse_mode': 'Markdown', 'reply_markup': reply_markup},
                timeout=10,
            )
        except Exception:
            Clock.schedule_once(lambda dt: _reset_btn("Échec d'envoi de la demande."), 0)
            return

        Clock.schedule_once(lambda dt: setattr(self.online_act_btn, 'text', 'En attente de validation...'), 0)
        offset = None
        try:
            resp = requests.get(f'https://api.telegram.org/bot{bot_token}/getUpdates', timeout=10).json()
            if resp.get('result'):
                offset = resp['result'][-1]['update_id'] + 1
        except Exception:
            pass

        timeout_end = time.time() + 900
        expected_key = hashlib.sha256(f'magpro_mobile_v6_{device_id}_secure_key'.encode()).hexdigest().lower()

        while time.time() < timeout_end:
            if not getattr(self, 'activation_dialog_ref', None):
                return
            try:
                params = {'timeout': 10, 'allowed_updates': ['message', 'callback_query']}
                if offset:
                    params['offset'] = offset
                resp = requests.get(f'https://api.telegram.org/bot{bot_token}/getUpdates', params=params, timeout=15)
                if resp.status_code == 200:
                    for result in resp.json().get('result', []):
                        offset = result['update_id'] + 1
                        if 'callback_query' in result:
                            cb = result['callback_query']
                            parts = cb.get('data', '').split('|')
                            cb_id = cb.get('id')
                            msg_id = cb.get('message', {}).get('message_id')
                            if len(parts) == 3 and parts[1] == 'VEND' and parts[2] == device_id:
                                if parts[0] == 'ACT_OK':
                                    requests.post(
                                        f'https://api.telegram.org/bot{bot_token}/answerCallbackQuery',
                                        json={'callback_query_id': cb_id, 'text': 'Application activée ✅'},
                                    )
                                    requests.post(
                                        f'https://api.telegram.org/bot{bot_token}/editMessageText',
                                        json={
                                            'chat_id': master_admin_id,
                                            'message_id': msg_id,
                                            'text': msg + '\n\n✅ *Statut : Activée avec succès*',
                                            'parse_mode': 'Markdown',
                                        },
                                    )
                                    Clock.schedule_once(lambda dt: self._apply_online_activation_ui(expected_key), 0)
                                    return
                                if parts[0] == 'ACT_NO':
                                    requests.post(
                                        f'https://api.telegram.org/bot{bot_token}/answerCallbackQuery',
                                        json={'callback_query_id': cb_id, 'text': 'Demande refusée ❌'},
                                    )
                                    requests.post(
                                        f'https://api.telegram.org/bot{bot_token}/editMessageText',
                                        json={
                                            'chat_id': master_admin_id,
                                            'message_id': msg_id,
                                            'text': msg + '\n\n❌ *Statut : Demande refusée*',
                                            'parse_mode': 'Markdown',
                                        },
                                    )
                                    Clock.schedule_once(lambda dt: _reset_btn("Demande refusée par l'administrateur."), 0)
                                    return
                        message = result.get('message', {})
                        txt = str(message.get('text', '')).strip().lower()
                        chat_id = str(message.get('chat', {}).get('id', ''))
                        if chat_id == str(master_admin_id) and txt == expected_key:
                            try:
                                requests.post(
                                    f'https://api.telegram.org/bot{bot_token}/sendMessage',
                                    json={
                                        'chat_id': master_admin_id,
                                        'text': (
                                            f"✅ *Application activée avec succès !*\n\n"
                                            f"📱 *Application :* {APP_NAME} (`v{APP_VERSION}`)\n"
                                            f"💻 *ID Appareil :* `{device_id}`"
                                        ),
                                        'parse_mode': 'Markdown',
                                    },
                                    timeout=10,
                                )
                            except Exception:
                                pass
                            Clock.schedule_once(lambda dt: self._apply_online_activation_ui(expected_key), 0)
                            return
            except Exception:
                pass
            time.sleep(3)

        Clock.schedule_once(lambda dt: _reset_btn("Délai d'attente expiré.", 'warning'), 0)

    def _apply_online_activation_ui(self, key: str):
        if hasattr(self, 'field_key'):
            self.field_key.text = key
        if hasattr(self, 'online_act_btn'):
            self.online_act_btn.text = 'Activé avec succès !'
            self.online_act_btn.icon = 'check-circle'
        self.validate_activation(key, getattr(self, 'activation_dialog_ref', None))

    def copy_to_clipboard(self, text: str):
        Clipboard.copy(str(text))
        self.notify('Copié dans le presse-papiers', 'success')

    def init_servers_config(self):
        if not self.store.exists('servers_config'):
            old_ip, old_ext, old_pin = '192.168.1.100', '', ''
            if self.store.exists('config'):
                cfg = self.store.get('config')
                old_ip = cfg.get('ip', '192.168.1.100')
                old_ext = cfg.get('ext_ip', '')
                old_pin = cfg.get('server_pin', '')
            default_srv = {
                'name': 'Magasin Principal',
                'local_ip': old_ip,
                'ext_ip': old_ext,
                'pin': old_pin,
            }
            self.store.put('servers_config', list=[default_srv], active_index=0)

    def apply_active_server(self):
        if not self.store.exists('servers_config'):
            self.init_servers_config()
        data = self.store.get('servers_config')
        servers = data.get('list', [])
        idx = data.get('active_index', 0)
        if not servers:
            return
        if idx >= len(servers):
            idx = 0
        active_srv = servers[idx]
        self.local_server_ip = active_srv.get('local_ip', '192.168.1.100')
        self.external_server_ip = active_srv.get('ext_ip', '')
        self.active_server_ip = self.local_server_ip
        is_seller = self.is_seller_mode
        if self.store.exists('config'):
            is_seller = self.store.get('config').get('seller_mode', is_seller)
        self.store.put(
            'config',
            ip=self.local_server_ip,
            ext_ip=self.external_server_ip,
            seller_mode=is_seller,
            server_pin=active_srv.get('pin', ''),
        )
        self._working_ping_url = None
        self._ping_generation = getattr(self, '_ping_generation', 0) + 1

        store_name = self.fix_text(active_srv.get('name', 'Magasin'))
        if hasattr(self, 'lbl_dash_store_name') and self.lbl_dash_store_name:
            self.lbl_dash_store_name.text = store_name
        if hasattr(self, 'lbl_current_magasin') and self.lbl_current_magasin:
            self.lbl_current_magasin.text = store_name
        if hasattr(self, 'icon_chevron_magasin') and self.icon_chevron_magasin:
            self.icon_chevron_magasin.opacity = 0 if len(servers) <= 1 else 1
        if hasattr(self, 'btn_current_magasin') and self.btn_current_magasin:
            if is_seller:
                self.btn_current_magasin.opacity = 0
                self.btn_current_magasin.height = 0
                self.btn_current_magasin.disabled = True
            else:
                self.btn_current_magasin.opacity = 1
                self.btn_current_magasin.height = dp(48)
                self.btn_current_magasin.disabled = False
        if self.status_bar_label and self.status_bar_bg:
            self.status_bar_label.text = 'Vérification du réseau...'
            self.status_bar_bg.md_bg_color = (0.72, 0.42, 0.0, 1)
            self.status_bar_bg.line_color = (0.58, 0.34, 0.0, 1)
            if self.status_bar_icon:
                self.status_bar_icon.icon = 'wifi-sync'
        if hasattr(self, 'login_status_icon'):
            self.login_status_icon.text_color = (0.95, 0.65, 0.1, 1)
        self.check_server_heartbeat(0)

    def check_server_heartbeat(self, dt):
        if self.sync_paused:
            self.is_server_reachable = False
            self._working_ping_url = None
            if self.status_bar_label and self.status_bar_bg:
                self.status_bar_label.text = 'Synchronisation arrêtée (PAUSE)'
                self.status_bar_bg.md_bg_color = (0.78, 0.12, 0.12, 1)
                self.status_bar_bg.line_color = (0.62, 0.08, 0.08, 1)
                if self.status_bar_icon:
                    self.status_bar_icon.icon = 'pause-circle-outline'
            return
        if getattr(self, '_heartbeat_in_flight', False):
            if (time.monotonic() - getattr(self, '_heartbeat_started_at', 0)) < 10.0:
                return
        threading.Thread(target=self._fast_heartbeat_worker, daemon=True).start()

    def _fast_heartbeat_worker(self):
        import concurrent.futures
        from requests.adapters import HTTPAdapter

        self._heartbeat_in_flight = True
        self._heartbeat_started_at = time.monotonic()
        gen = getattr(self, '_ping_generation', 0)

        try:
            ext_ip = str(self.external_server_ip).strip()
            loc_ip = str(self.local_server_ip).strip()
            clean_ext = ext_ip.replace('https://', '').replace('http://', '').strip('/')
            clean_loc = loc_ip.replace('http://', '').replace('https://', '').strip('/')
            headers = ApiClient.build_headers(extra={'Connection': 'keep-alive'})

            def _new_session():
                s = requests.Session()
                adapter = HTTPAdapter(pool_connections=4, pool_maxsize=4)
                s.mount('http://', adapter)
                s.mount('https://', adapter)
                return s

            session = getattr(self, '_heartbeat_session', None)
            if session is None or getattr(self, '_heartbeat_session_gen', -1) != gen:
                if session is not None:
                    try:
                        session.close()
                    except Exception:
                        pass
                session = _new_session()
                self._heartbeat_session = session
                self._heartbeat_session_gen = gen
                self._working_ping_url = None
                self._local_probe_counter = 0

            is_online = False
            pin_rejected = False
            confirmed_ip = loc_ip
            ping_ms = 0

            def _is_local_url(u: str) -> bool:
                return bool(clean_loc and clean_loc in u and not (clean_ext and clean_ext in u))

            def _measure(sess, target_url: str, timeout_s: float = 2.0):
                t0 = time.perf_counter()
                resp = sess.get(target_url, headers=headers, timeout=timeout_s, verify=False)
                ms = max(1, int((time.perf_counter() - t0) * 1000))
                return resp, ms

            cached_url = getattr(self, '_working_ping_url', None)
            if cached_url:
                try:
                    res, elapsed_ms = _measure(session, cached_url, 2.0)
                    if res.status_code == 200:
                        is_online = True
                        ping_ms = elapsed_ms
                        final_u = str(getattr(res, 'url', '') or cached_url)
                        self._working_ping_url = final_u
                        confirmed_ip = ext_ip if (clean_ext and clean_ext in final_u) else loc_ip
                    elif res.status_code == 403:
                        pin_rejected = True
                        self._working_ping_url = None
                    else:
                        self._working_ping_url = None
                except requests.exceptions.RequestException:
                    try:
                        session.close()
                    except Exception:
                        pass
                    session = _new_session()
                    self._heartbeat_session = session
                    self._heartbeat_session_gen = gen
                    try:
                        res, elapsed_ms = _measure(session, cached_url, 1.5)
                        if res.status_code == 200:
                            is_online = True
                            ping_ms = elapsed_ms
                            final_u = str(getattr(res, 'url', '') or cached_url)
                            self._working_ping_url = final_u
                            confirmed_ip = ext_ip if (clean_ext and clean_ext in final_u) else loc_ip
                        elif res.status_code == 403:
                            pin_rejected = True
                            self._working_ping_url = None
                        else:
                            self._working_ping_url = None
                    except Exception:
                        self._working_ping_url = None

            if is_online and confirmed_ip == ext_ip and clean_loc:
                cnt = getattr(self, '_local_probe_counter', 0) + 1
                self._local_probe_counter = cnt
                if cnt % 6 == 0:
                    for loc_url in (f'http://{clean_loc}:{API_PORT}/api/ping', f'http://{clean_loc}/api/ping'):
                        try:
                            t0 = time.perf_counter()
                            r_loc = requests.get(loc_url, headers=headers, timeout=0.6, verify=False)
                            if r_loc.status_code == 200:
                                loc_ms = max(1, int((time.perf_counter() - t0) * 1000))
                                self._working_ping_url = str(getattr(r_loc, 'url', '') or loc_url)
                                confirmed_ip = loc_ip
                                ping_ms = loc_ms
                                try:
                                    r_warm, warm_ms = _measure(session, self._working_ping_url, 0.8)
                                    if r_warm.status_code == 200:
                                        ping_ms = warm_ms
                                except Exception:
                                    pass
                                break
                        except Exception:
                            continue

            if not is_online and gen == getattr(self, '_ping_generation', 0):
                urls_to_test = ApiClient.candidate_urls(loc_ip, ext_ip, '/api/ping')
                if urls_to_test:
                    def _probe_one(u):
                        try:
                            t0 = time.perf_counter()
                            r = requests.get(u, headers=headers, timeout=2.0, verify=False)
                            ms = max(1, int((time.perf_counter() - t0) * 1000))
                            return u, r.status_code, str(getattr(r, 'url', '') or u), ms
                        except Exception:
                            return u, None, u, 9999

                    with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(urls_to_test), 4)) as ex:
                        results = list(ex.map(_probe_one, urls_to_test))

                    ok_results = [item for item in results if item[1] == 200]
                    if any(item[1] == 403 for item in results):
                        pin_rejected = True

                    if ok_results:
                        ok_results.sort(key=lambda item: (0 if _is_local_url(item[2]) else 1, item[3]))
                        _, _, best_url, best_ms = ok_results[0]
                        is_online = True
                        ping_ms = best_ms
                        self._working_ping_url = best_url
                        confirmed_ip = ext_ip if (clean_ext and clean_ext in best_url) else loc_ip

                        try:
                            r1, ms1 = _measure(session, best_url, 2.0)
                            if r1.status_code == 200:
                                ping_ms = ms1
                                conn_hdr = str(r1.headers.get('Connection', '') or '').lower()
                                if conn_hdr != 'close':
                                    r2, ms2 = _measure(session, best_url, 2.0)
                                    if r2.status_code == 200:
                                        ping_ms = ms2
                        except Exception:
                            pass

            if gen != getattr(self, '_ping_generation', 0):
                return

            if not is_online and pin_rejected:
                Clock.schedule_once(lambda dt: self.notify('Code PIN du serveur incorrect !', 'error'), 0)
            self._finalize_ping_ui(is_online, ping_ms, confirmed_ip)
        finally:
            self._heartbeat_in_flight = False

    @mainthread
    def _finalize_ping_ui(self, success: bool, ping_ms: int, confirmed_ip: str):
        if success:
            self.last_ping = ping_ms
            self.active_server_ip = confirmed_ip
            self._on_heartbeat_success()
            if hasattr(self, 'login_status_icon'):
                self.login_status_icon.text_color = (0.1, 0.85, 0.35, 1)
        else:
            self._on_heartbeat_fail_final()
            if hasattr(self, 'login_status_icon'):
                self.login_status_icon.text_color = (0.95, 0.25, 0.25, 1)

    def _check_monthly_cache_refresh(self):
        try:
            if not self.store:
                return
            now = time.time()
            cache_ttl_seconds = 30 * 86400
            if not self.store.exists('cache_meta'):
                self.store.put('cache_meta', last_clean=now)
                return
            last_clean = float(self.store.get('cache_meta').get('last_clean', 0) or 0)
            if now - last_clean < cache_ttl_seconds:
                return

            self.store.put('cache_meta', last_clean=now)
            if self.cache_store:
                for c_key in list(self.cache_store.keys()):
                    try:
                        self.cache_store.delete(c_key)
                    except Exception:
                        pass
            for fname in ('remote_stores_cache.json', 'local_stats.json'):
                fpath = os.path.join(self.data_dir, fname)
                if os.path.exists(fpath):
                    try:
                        os.remove(fpath)
                    except Exception:
                        pass
            img_dir = getattr(self, 'image_cache_dir', os.path.join(self.data_dir, 'img_cache'))
            if os.path.exists(img_dir):
                for img_file in os.listdir(img_dir):
                    img_path = os.path.join(img_dir, img_file)
                    if os.path.isfile(img_path):
                        try:
                            os.remove(img_path)
                        except Exception:
                            pass
            if hasattr(self, '_downloading_images'):
                self._downloading_images.clear()
            if self.sm and self.sm.current != 'login':
                self.fetch_products()
                self.fetch_categories()
                self.fetch_entities('account')
                self.fetch_entities('supplier')
                self.fetch_store_info()
        except Exception:
            pass

    def _on_heartbeat_success(self):
        self.is_server_reachable = True
        self.silent_user_check()
        unsynced = [
            k for k in self.offline_store.keys()
            if not self.offline_store.get(k).get('synced', False)
            and not self.offline_store.get(k).get('sync_error')
        ]
        if unsynced:
            self.try_sync_offline_data()
        self.sync_gps_data()
        self._check_monthly_cache_refresh()

        if self.is_offline_mode:
            self.is_offline_mode = False
            net_lbl = 'Local' if self.active_server_ip == self.local_server_ip else 'Externe'
            self.notify(f'Connexion rétablie ({net_lbl})', 'success')
            self.fetch_products()
            self.fetch_categories()
            self.fetch_entities('account')
            self.fetch_entities('supplier')
            self.fetch_store_info()

        if not self._notify_event:
            self._reset_notification_state(0)
        if not self.store.exists('print_header') or (time.time() - self._last_store_info_fetch > 15):
            self.fetch_store_info()

    def _on_heartbeat_fail_final(self):
        if self.is_server_reachable:
            self.is_server_reachable = False
            self.is_offline_mode = True
            self.notify('Mode hors ligne (connexion perdue)', 'error')
        if not self._notify_event:
            self._reset_notification_state(0)

    def notify(self, text: str, msg_type: str = 'info'):
        if threading.current_thread() is threading.main_thread():
            self._apply_notify_ui(str(text), msg_type)
        else:
            Clock.schedule_once(lambda dt, t=str(text), m=msg_type: self._apply_notify_ui(t, m), 0)

    def _sync_status_bar_fit(self, *args):
        bar = getattr(self, 'status_bar_bg', None)
        lbl = getattr(self, 'status_bar_label', None)
        ico = getattr(self, 'status_bar_icon', None)
        inner = getattr(self, '_status_inner_box', None)
        sp_l = getattr(self, '_status_spacer_l', None)
        sp_r = getattr(self, '_status_spacer_r', None)
        if not bar or not lbl or not ico or not inner or not sp_l or not sp_r:
            return
        if bar.width <= 0:
            return

        pad = list(getattr(bar, 'padding', None) or [dp(12), dp(6), dp(12), dp(6)])
        pad_x = (float(pad[0]) + float(pad[2])) if len(pad) >= 4 else (float(pad[0]) * 2.0)
        pad_y = (float(pad[1]) + float(pad[3])) if len(pad) >= 4 else (float(pad[1]) * 2.0)
        gap = float(getattr(inner, 'spacing', dp(8)) or 0)
        ico_w = float(ico.width or dp(18))
        max_lbl_w = max(dp(20), float(bar.width) - pad_x - ico_w - gap)

        cur_sp = 12.0
        min_sp = 10.5
        lbl.shorten = False
        lbl.max_lines = 0
        lbl.text_size = (None, None)
        lbl.font_size = f'{cur_sp}sp'
        lbl.texture_update()
        nat_w, nat_h = lbl.texture_size

        while nat_w > max_lbl_w and cur_sp > min_sp:
            cur_sp = max(min_sp, cur_sp - 0.5)
            lbl.font_size = f'{cur_sp}sp'
            lbl.texture_update()
            nat_w, nat_h = lbl.texture_size

        if nat_w <= max_lbl_w:
            sp_l.size_hint_x = 1
            sp_r.size_hint_x = 1
            lbl.halign = 'center'
            lbl.text_size = (None, None)
            lbl.width = max(dp(1), float(nat_w))
            lbl.height = max(dp(22), float(nat_h))
            inner.width = ico_w + gap + lbl.width
            inner.height = max(float(ico.height or dp(18)), lbl.height)
            bar.height = max(dp(40), inner.height + pad_y + dp(2))
        else:
            sp_l.size_hint_x = 0
            sp_l.width = 0
            sp_r.size_hint_x = 0
            sp_r.width = 0
            lbl.halign = 'left'
            lbl.text_size = (max_lbl_w, None)
            lbl.texture_update()
            _, wrap_h = lbl.texture_size
            lbl.width = max_lbl_w
            lbl.height = max(dp(22), float(wrap_h))
            inner.width = ico_w + gap + max_lbl_w
            inner.height = max(float(ico.height or dp(18)), lbl.height)
            bar.height = max(dp(40), inner.height + pad_y + dp(4))

    def _apply_notify_ui(self, text: str, msg_type: str):
        if not self.status_bar_label or not self.status_bar_bg:
            return
        styles = {
            'success': ((0.05, 0.56, 0.26, 1), (0.04, 0.44, 0.20, 1), 'check-circle-outline'),
            'error': ((0.80, 0.12, 0.14, 1), (0.64, 0.08, 0.10, 1), 'alert-circle-outline'),
            'warning': ((0.88, 0.46, 0.02, 1), (0.72, 0.36, 0.0, 1), 'alert-outline'),
            'info': ((0.14, 0.36, 0.65, 1), (0.10, 0.28, 0.54, 1), 'information-outline'),
        }
        bg_c, line_c, ico_name = styles.get(msg_type, styles['info'])
        clean_text = re.sub(r'\s+', ' ', str(text or '')).strip()
        Animation.cancel_all(self.status_bar_bg)
        self.status_bar_label.markup = False
        self.status_bar_label.text = ar_visual(clean_text)
        if self.status_bar_icon:
            self.status_bar_icon.icon = ico_name
            self.status_bar_icon.text_color = (1, 1, 1, 1)
        self._sync_status_bar_fit()
        Animation(md_bg_color=bg_c, line_color=line_c, duration=0.18).start(self.status_bar_bg)
        if self._notify_event:
            self._notify_event.cancel()
        duration = 4.0 if len(clean_text) > 45 else 3.0
        self._notify_event = Clock.schedule_once(self._reset_notification_state, duration)

    def _reset_notification_state(self, dt):
        if not self.status_bar_label or not self.status_bar_bg:
            return
        self.status_bar_label.markup = True
        self._notify_event = None
        if self.sync_paused:
            self.status_bar_label.text = 'Synchronisation arrêtée (PAUSE)'
            self.status_bar_bg.md_bg_color = (0.78, 0.12, 0.12, 1)
            self.status_bar_bg.line_color = (0.62, 0.08, 0.08, 1)
            if self.status_bar_icon:
                self.status_bar_icon.icon = 'pause-circle-outline'
                self.status_bar_icon.text_color = (1, 1, 1, 1)
            self._sync_status_bar_fit()
            return

        pending = len([
            k for k in self.offline_store.keys()
            if not self.offline_store.get(k).get('synced', False)
        ])
        sync_errors = len([
            k for k in self.offline_store.keys()
            if not self.offline_store.get(k).get('synced', False)
            and self.offline_store.get(k).get('sync_error')
        ])

        ping_display = ''
        bg_color = (0.14, 0.16, 0.20, 1)
        line_color = (0.24, 0.27, 0.33, 1)
        ico_name = 'wifi-off'
        ico_col = (0.78, 0.82, 0.88, 1)

        if self.is_server_reachable:
            is_ext = self.active_server_ip != self.local_server_ip
            green_limit = 180 if is_ext else 100
            orange_limit = 350 if is_ext else 250
            if self.last_ping < green_limit:
                bg_color = (0.05, 0.56, 0.26, 1)
                line_color = (0.04, 0.44, 0.20, 1)
            elif self.last_ping < orange_limit:
                bg_color = (0.85, 0.45, 0.0, 1)
                line_color = (0.70, 0.35, 0.0, 1)
            else:
                bg_color = (0.78, 0.12, 0.12, 1)
                line_color = (0.62, 0.08, 0.08, 1)
            ico_name = 'wifi'
            ico_col = (1, 1, 1, 1)
            ping_display = f' • [color=FFFFFF][b]{self.last_ping}ms[/b][/color]'

        if sync_errors > 0:
            self.status_bar_bg.md_bg_color = (0.78, 0.12, 0.12, 1)
            self.status_bar_bg.line_color = (0.62, 0.08, 0.08, 1)
            if self.status_bar_icon:
                self.status_bar_icon.icon = 'alert-circle-outline'
                self.status_bar_icon.text_color = (1, 1, 1, 1)
            self.status_bar_label.text = f'Erreurs de sync : {sync_errors}{ping_display}'
        elif pending > 0:
            self.status_bar_bg.md_bg_color = (0.85, 0.45, 0.0, 1)
            self.status_bar_bg.line_color = (0.70, 0.35, 0.0, 1)
            if self.status_bar_icon:
                self.status_bar_icon.icon = 'cloud-sync-outline'
                self.status_bar_icon.text_color = (1, 1, 1, 1)
            self.status_bar_label.text = f'En attente : {pending}{ping_display}'
        elif self.is_server_reachable:
            net = 'Local' if self.active_server_ip == self.local_server_ip else 'Ext'
            self.status_bar_bg.md_bg_color = bg_color
            self.status_bar_bg.line_color = line_color
            if self.status_bar_icon:
                self.status_bar_icon.icon = ico_name
                self.status_bar_icon.text_color = ico_col
            self.status_bar_label.text = f'Connecté ({net}){ping_display}'
        else:
            self.status_bar_bg.md_bg_color = (0.14, 0.16, 0.20, 1)
            self.status_bar_bg.line_color = (0.24, 0.27, 0.33, 1)
            if self.status_bar_icon:
                self.status_bar_icon.icon = 'wifi-off'
                self.status_bar_icon.text_color = (0.78, 0.82, 0.88, 1)
            self.status_bar_label.text = 'Hors Ligne'
        self._sync_status_bar_fit()

    def fetch_store_info(self):
        if not self.is_server_reachable:
            return
        self._last_store_info_fetch = time.time()
        UrlRequest(f'{self.api_base}/api/store_info', on_success=self._save_store_info_callback)

    def _save_store_info_callback(self, req, res):
        if isinstance(res, dict):
            allow_neg = bool(res.get('allow_negative_stock', False))
            self.allow_negative_stock = allow_neg
            self.maps_enabled = bool(res.get('maps_enabled', False))
            self.store.put(
                'print_header',
                name=res.get('name', 'MagPro Store'),
                address=res.get('address', ''),
                phone=res.get('phone', ''),
                allow_negative_stock=allow_neg,
            )

    def try_sync_offline_data(self):
        if self.sync_paused or not self.is_server_reachable or self.is_syncing_offline_data:
            return
        keys = list(self.offline_store.keys())
        unsynced = [
            k for k in keys
            if not self.offline_store.get(k).get('synced', False)
            and not self.offline_store.get(k).get('sync_error')
        ]
        if not unsynced:
            self._reset_notification_state(0)
            return

        self.is_syncing_offline_data = True
        sorted_keys = sorted(unsynced, key=lambda x: int(x.split('_')[0]) if x.split('_')[0].isdigit() else 0)
        key = sorted_keys[0]
        item_data = self.offline_store.get(key)
        data = item_data.get('order_data', {})

        endpoint = '/api/submit_order'
        if data.get('is_simple_payment'):
            endpoint = '/api/submit_payment'
        elif data.get('doc_type') == DOC_DS:
            endpoint = '/api/submit_driver_request'
        elif data.get('is_expense'):
            endpoint = '/api/add_expense'

        def _next_step():
            self.is_syncing_offline_data = False
            Clock.schedule_once(lambda d: self.try_sync_offline_data(), 0.4)

        def on_success(req, res):
            if isinstance(res, dict) and res.get('status') == 'error':
                err_txt = ServerProtocol.translate_server_error_fr(res.get('message', ''))
                item_data['sync_error'] = err_txt
                self.offline_store.put(key, **item_data)
                self.notify(f'Sync refusée : {err_txt}', 'error')
                _next_step()
                return

            item_data['synced'] = True
            item_data['sync_timestamp'] = time.time()
            item_data.pop('sync_error', None)
            if isinstance(res, dict):
                if res.get('server_id'):
                    data['server_id'] = res['server_id']
                if res.get('invoice_number'):
                    data['invoice_number'] = res['invoice_number']
            item_data['order_data'] = data
            self.offline_store.put(key, **item_data)
            doc_name = data.get('doc_type', 'Op')
            if data.get('is_expense'):
                doc_name = 'Dépense'
            self.notify(f'Sync OK : {doc_name}', 'success')
            _next_step()

        def on_failure(req, res):
            is_biz_reject, err_txt = ApiClient.extract_error_message(req, res)
            if is_biz_reject:
                item_data['sync_error'] = err_txt
                self.offline_store.put(key, **item_data)
                self.notify(f'Sync refusée : {err_txt}', 'error')
                _next_step()
            else:
                self.is_syncing_offline_data = False

        def on_error(req, err):
            self.is_syncing_offline_data = False

        UrlRequest(
            f'{self.api_base}{endpoint}',
            req_body=json.dumps(data),
            method='POST',
            on_success=on_success,
            on_failure=on_failure,
            on_error=on_error,
            timeout=10,
        )

    def show_server_error_dialog(self, title: str, message: str):
        if getattr(self, 'server_alert_dialog', None):
            try:
                self.server_alert_dialog.dismiss()
            except Exception:
                pass
        self.server_alert_dialog = self._ui_info_dialog(
            title=self.fix_text(title),
            message=self.fix_text(str(message)),
            button_text='COMPRIS',
            icon='alert-circle-outline',
            markup=True,
        )

    def _build_login_screen(self):
        screen = MDScreen(name='login')
        screen.md_bg_color = (0.93, 0.95, 0.99, 1)
        layout = MDFloatLayout()

        primary_blue = (0.05, 0.32, 0.76, 1)
        accent_sky = (0.45, 0.84, 1.0, 0.95)
        soft_border = (0.76, 0.85, 0.97, 1)

        top_banner = MDCard(
            size_hint=(1, 0.42),
            pos_hint={'top': 1},
            radius=[0, 0, 34, 34],
            elevation=0,
            md_bg_color=primary_blue,
        )
        layout.add_widget(top_banner)

        top_left = MDBoxLayout(
            orientation='horizontal',
            adaptive_size=True,
            spacing=dp(10),
            pos_hint={'top': 0.975, 'x': 0.04},
        )
        top_left.add_widget(
            MDIcon(
                icon='store-check',
                font_size='24sp',
                size_hint=(None, None),
                size=(dp(26), dp(26)),
                halign='center',
                valign='middle',
                pos_hint={'center_y': 0.5},
                theme_text_color='Custom',
                text_color=(0.65, 0.89, 1.0, 1),
            )
        )
        brand_col = MDBoxLayout(
            orientation='vertical',
            adaptive_size=True,
            spacing=dp(4),
            pos_hint={'center_y': 0.5},
        )
        brand_col.add_widget(
            MDLabel(
                text='VENTE & GESTION',
                bold=True,
                font_size='11.5sp',
                theme_text_color='Custom',
                text_color=(1, 1, 1, 0.95),
                adaptive_size=True,
            )
        )
        brand_col.add_widget(
            MDCard(
                size_hint=(None, None),
                size=(dp(145), dp(2.5)),
                radius=[dp(1.5)],
                elevation=0,
                md_bg_color=accent_sky,
            )
        )
        top_left.add_widget(brand_col)
        layout.add_widget(top_left)

        top_right = MDBoxLayout(
            orientation='horizontal',
            adaptive_size=True,
            spacing=dp(8),
            pos_hint={'top': 0.98, 'right': 0.97},
        )
        status_pill = MDCard(
            size_hint=(None, None),
            size=(dp(36), dp(36)),
            radius=[18],
            elevation=0,
            md_bg_color=(1, 1, 1, 0.16),
            line_color=(1, 1, 1, 0.25),
            line_width=1,
            pos_hint={'center_y': 0.5},
        )
        s_fl = MDFloatLayout()
        self.login_status_icon = MDIcon(
            icon='circle',
            font_size='20sp',
            size_hint=(None, None),
            size=(dp(22), dp(22)),
            halign='center',
            valign='middle',
            pos_hint={'center_x': 0.5, 'center_y': 0.5},
            theme_text_color='Custom',
            text_color=(0.95, 0.65, 0.1, 1),
        )
        s_fl.add_widget(self.login_status_icon)
        status_pill.add_widget(s_fl)
        top_right.add_widget(status_pill)
        top_right.add_widget(
            self._ui_icon_pill(
                'cog-outline',
                (1, 1, 1, 0.18),
                (1, 1, 1, 1),
                on_release=self.open_ip_settings,
                size_dp=38,
                radius=19,
                icon_size='21sp',
                border_color=(1, 1, 1, 0.28),
            )
        )
        layout.add_widget(top_right)

        card_login = MDCard(
            orientation='vertical',
            size_hint=(0.88, None),
            adaptive_height=True,
            pos_hint={'center_x': 0.5, 'center_y': 0.51},
            padding=[dp(24), dp(24), dp(24), dp(24)],
            spacing=dp(12),
            radius=[24, 24, 24, 24],
            elevation=4,
            md_bg_color=(1, 1, 1, 1),
            line_color=soft_border,
            line_width=1.2,
        )

        icon_badge = self._ui_icon_pill(
            'store-check',
            (0.90, 0.95, 1, 1),
            primary_blue,
            size_dp=72,
            radius=36,
            icon_size='38sp',
            border_color=(0.72, 0.84, 0.98, 1),
        )
        icon_badge.pos_hint = {'center_x': 0.5}
        card_login.add_widget(icon_badge)

        title_box = MDBoxLayout(orientation='vertical', size_hint_y=None, adaptive_height=True, spacing=dp(2))
        title_box.add_widget(
            MDLabel(
                text=APP_NAME,
                halign='center',
                font_style='H5',
                bold=True,
                adaptive_height=True,
                theme_text_color='Custom',
                text_color=(0.06, 0.14, 0.28, 1),
            )
        )
        title_box.add_widget(
            MDLabel(
                text='Espace Vendeur & Gestion',
                halign='center',
                font_style='Caption',
                bold=True,
                theme_text_color='Custom',
                text_color=(0.36, 0.46, 0.62, 1),
                adaptive_height=True,
            )
        )
        card_login.add_widget(title_box)

        self.btn_current_magasin = MDCard(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(48),
            radius=[12, 12, 12, 12],
            md_bg_color=(0.94, 0.97, 1, 1),
            line_color=(0.74, 0.85, 0.97, 1),
            line_width=1.1,
            padding=[dp(14), 0, dp(12), 0],
            spacing=dp(10),
            ripple_behavior=True,
            elevation=0,
            on_release=self.open_magasin_selector,
        )
        self.btn_current_magasin.add_widget(
            MDIcon(
                icon='store-marker-outline',
                theme_text_color='Custom',
                text_color=primary_blue,
                font_size='21sp',
                size_hint=(None, None),
                size=(dp(22), dp(22)),
                pos_hint={'center_y': 0.5},
            )
        )
        self.lbl_current_magasin = MDLabel(
            text='Chargement...',
            theme_text_color='Custom',
            text_color=(0.05, 0.28, 0.66, 1),
            bold=True,
            halign='center',
            valign='middle',
            font_name='ArabicFont',
            font_size='15sp',
            shorten=True,
        )
        self.btn_current_magasin.add_widget(self.lbl_current_magasin)
        self.icon_chevron_magasin = MDIcon(
            icon='chevron-down',
            theme_text_color='Custom',
            text_color=primary_blue,
            font_size='22sp',
            size_hint=(None, None),
            size=(dp(22), dp(22)),
            pos_hint={'center_y': 0.5},
        )
        self.btn_current_magasin.add_widget(self.icon_chevron_magasin)
        card_login.add_widget(self.btn_current_magasin)

        saved_user = 'ADMIN'
        if self.store.exists('credentials'):
            saved_user = self.store.get('credentials').get('username', 'ADMIN')
        elif self.store.exists('last_login'):
            saved_user = self.store.get('last_login').get('username', 'ADMIN')
        self.current_user_name = saved_user

        user_card = MDCard(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(64),
            radius=[12],
            elevation=0,
            md_bg_color=(0.98, 0.99, 1, 1),
            line_color=soft_border,
            line_width=1.1,
            padding=[dp(14), dp(8), dp(12), dp(4)],
            spacing=dp(8),
        )
        user_card.add_widget(
            MDIcon(
                icon='account-outline',
                theme_text_color='Custom',
                text_color=primary_blue,
                font_size='22sp',
                size_hint_x=None,
                width=dp(24),
                pos_hint={'center_y': 0.5},
            )
        )
        self.username_field = SmartTextField(
            hint_text='Utilisateur',
            text=self.current_user_name,
            mode='line',
            active_line=True,
            line_color_normal=(0.62, 0.70, 0.82, 0.75),
            line_color_focus=primary_blue,
            pos_hint={'center_y': 0.5},
        )
        user_card.add_widget(self.username_field)
        card_login.add_widget(user_card)

        pass_card = MDCard(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(64),
            radius=[12],
            elevation=0,
            md_bg_color=(0.98, 0.99, 1, 1),
            line_color=soft_border,
            line_width=1.1,
            padding=[dp(14), dp(8), dp(4), dp(4)],
            spacing=dp(8),
        )
        pass_card.add_widget(
            MDIcon(
                icon='lock-outline',
                theme_text_color='Custom',
                text_color=primary_blue,
                font_size='22sp',
                size_hint_x=None,
                width=dp(24),
                pos_hint={'center_y': 0.5},
            )
        )
        self.password_field = SmartTextField(
            hint_text='Mot de passe',
            password=True,
            mode='line',
            active_line=True,
            line_color_normal=(0.62, 0.70, 0.82, 0.75),
            line_color_focus=primary_blue,
            pos_hint={'center_y': 0.5},
        )
        self.password_field.bind(on_text_validate=self.do_login)
        pass_card.add_widget(self.password_field)
        pass_card.add_widget(
            MDIconButton(
                icon='eye-off-outline',
                theme_text_color='Secondary',
                icon_size='20sp',
                pos_hint={'center_y': 0.5},
                on_release=lambda b: [
                    setattr(self.password_field, 'password', not self.password_field.password),
                    setattr(b, 'icon', 'eye-off-outline' if self.password_field.password else 'eye-outline'),
                ],
            )
        )
        card_login.add_widget(pass_card)

        card_login.add_widget(
            self._ui_card_btn(
                'SE CONNECTER',
                primary_blue,
                icon='login',
                height=50,
                font_size='15.5sp',
                elevation=2,
                on_release=self.do_login,
            )
        )
        layout.add_widget(card_login)

        layout.add_widget(
            MDLabel(
                text=f'{APP_NAME} v{APP_VERSION} © {COPYRIGHT_YEAR}',
                halign='center',
                pos_hint={'center_x': 0.5, 'y': 0.03},
                size_hint_y=None,
                height=dp(20),
                font_style='Caption',
                bold=True,
                theme_text_color='Custom',
                text_color=(0.32, 0.44, 0.62, 1),
            )
        )
        screen.add_widget(layout)
        return screen

    def _auto_login_check(self, dt):
        if self.store.exists('config'):
            self.is_seller_mode = self.store.get('config').get('seller_mode', False)
        if self.store.exists('credentials'):
            creds = self.store.get('credentials')
            saved_user = creds.get('username', '')
            saved_pass = creds.get('password', '')
            self.user_sales_mode = creds.get('sales_mode', LOC_STORE)
            self.username_field.set_raw_value(saved_user)
            self.password_field.set_raw_value(saved_pass)
            Clock.schedule_once(self.username_field._sync_hint_position, 0)
            Clock.schedule_once(self.password_field._sync_hint_position, 0)
            self.current_user_name = saved_user
            self.update_dashboard_layout()
            self.update_location_display()
            if saved_user:
                self.do_login(None)

    def do_login(self, x):
        now = time.time()
        if getattr(self, '_is_logging_in', False) or (now - getattr(self, '_last_login_click_time', 0) < 1.2):
            return
        self._last_login_click_time = now

        username = self.username_field.get_value().strip()
        password = self.password_field.get_value().strip()
        if not username:
            self.show_login_error_dialog("Veuillez saisir votre nom d'utilisateur.")
            return
        self._is_logging_in = True
        self.notify('Connexion en cours...', 'info')
        threading.Thread(target=self._threaded_login_worker, args=(username, password), daemon=True).start()

    def _threaded_login_worker(self, username: str, password: str):
        payload = {'username': username, 'password': password}
        urls_to_test = ApiClient.candidate_urls(self.local_server_ip, self.external_server_ip, '/api/login')
        pin = ''
        if self.store.exists('servers_config'):
            cfg = self.store.get('servers_config')
            idx = cfg.get('active_index', 0)
            srvs = cfg.get('list', [])
            if srvs and idx < len(srvs):
                pin = srvs[idx].get('pin', '')
        headers = ApiClient.build_headers(pin=pin, extra={'Connection': 'close'})
        clean_ext = str(self.external_server_ip or '').replace('https://', '').replace('http://', '').strip('/')

        success_res = None
        http_status = None
        winning_ip = self.local_server_ip

        for url in urls_to_test:
            try:
                res = requests.post(url, json=payload, headers=headers, timeout=5.0, verify=False)
                http_status = res.status_code
                try:
                    body_json = res.json()
                except Exception:
                    body_json = {}
                if res.status_code == 200:
                    success_res = body_json
                    winning_ip = self.external_server_ip if (clean_ext and clean_ext in url) else self.local_server_ip
                    break
                if res.status_code in (401, 403, 404):
                    success_res = body_json
                    if res.status_code == 403 and not success_res.get('message'):
                        success_res['message'] = 'Accès refusé : Code PIN serveur invalide.'
                    break
            except Exception:
                continue

        if success_res is not None:
            Clock.schedule_once(lambda dt: self._handle_threaded_login_result(success_res, http_status, winning_ip), 0)
        else:
            Clock.schedule_once(lambda dt: self.check_offline_access('Serveur inaccessible (hors ligne)'), 0)

    def _handle_threaded_login_result(self, res: dict, http_status: int, winning_ip: str):
        self._is_logging_in = False
        self.active_server_ip = winning_ip
        self.is_server_reachable = True
        if http_status == 200 and res.get('status') == 'success':
            self.login_success(res)
        elif http_status == 403:
            self.show_login_error_dialog(ServerProtocol.translate_server_error_fr(res.get('message', 'Code PIN invalide.')))
        else:
            self.check_offline_access(ServerProtocol.translate_server_error_fr(res.get('message', 'Identifiants incorrects.')))

    def login_success(self, res: dict):
        self.current_user_name = self.username_field.get_value().strip()
        self.user_sales_mode = res.get('sales_mode', LOC_STORE) or LOC_STORE
        role = str(res.get('role', '')).strip()
        self.is_seller_mode = ServerProtocol.is_seller_role(role)
        if self.is_seller_mode:
            self.notify('Mode Vendeur activé', 'info')

        self.store.put(
            'credentials',
            username=self.current_user_name,
            password=self.password_field.get_value().strip(),
            sales_mode=self.user_sales_mode,
        )
        current_pin = self.store.get('config').get('server_pin', '') if self.store.exists('config') else ''
        self.store.put(
            'config',
            ip=self.local_server_ip,
            ext_ip=self.external_server_ip,
            seller_mode=self.is_seller_mode,
            server_pin=current_pin,
        )
        self.store.put('last_login', username=self.current_user_name)
        self.is_offline_mode = False
        self.is_server_reachable = True
        self.sm.current = 'dashboard'

        self.fetch_products()
        self.fetch_categories()
        self.fetch_entities('account')
        self.fetch_entities('supplier')
        self.fetch_store_info()
        self.check_and_load_stats()
        self.update_dashboard_layout()
        self.update_location_display()
        self.start_auto_refresh()
        if platform == 'android':
            Clock.schedule_once(lambda dt: self.start_gps_service(), 1)

    def show_login_error_dialog(self, message: str):
        if getattr(self, 'login_error_dialog', None):
            try:
                self.login_error_dialog.dismiss()
            except Exception:
                pass
        self.login_error_dialog = self._ui_info_dialog(
            title='Erreur de connexion',
            message=f'{message}\n\nVeuillez vérifier vos informations.',
            button_text='RÉESSAYER',
            icon='account-alert-outline',
            markup=False,
        )

    def check_offline_access(self, error_msg_if_failed: str = 'Erreur de connexion'):
        self._is_logging_in = False
        if self.store.exists('credentials'):
            creds = self.store.get('credentials')
            if (
                self.username_field.get_value().strip() == creds.get('username', '')
                and self.password_field.get_value().strip() == creds.get('password', '')
            ):
                if self.cache_store.exists('products'):
                    self.notify('Mode Hors Ligne', 'warning')
                    self.is_offline_mode = True
                    self.current_user_name = self.username_field.get_value().strip()
                    self.user_sales_mode = creds.get('sales_mode', LOC_STORE)
                    self.store.put('last_login', username=self.current_user_name)
                    self.sm.current = 'dashboard'
                    self.load_products_from_cache()
                    if self.cache_store.exists('clients'):
                        self.all_clients = self.cache_store.get('clients').get('data', [])
                    if self.cache_store.exists('suppliers'):
                        self.all_suppliers = self.cache_store.get('suppliers').get('data', [])
                    self.update_dashboard_layout()
                    self.update_location_display()
                    self.check_and_load_stats()
                    if platform == 'android':
                        Clock.schedule_once(lambda dt: self.start_gps_service(), 1)
                    return
                self.show_login_error_dialog('Aucune donnée locale enregistrée pour le mode hors ligne.')
                return
        self.show_login_error_dialog(error_msg_if_failed)

    def silent_user_check(self):
        if not self.store.exists('credentials'):
            return
        creds = self.store.get('credentials')
        user = creds.get('username', '')
        pwd = creds.get('password', '')
        if not user:
            return

        def on_silent_success(req, res):
            if not isinstance(res, dict) or res.get('status') != 'success':
                return
            server_sales_mode = res.get('sales_mode', LOC_STORE) or LOC_STORE
            if self.user_sales_mode != server_sales_mode:
                self.user_sales_mode = server_sales_mode
                self.store.put('credentials', username=user, password=pwd, sales_mode=server_sales_mode)
                self.update_location_display()
                self.update_dashboard_layout()
                self.notify(f'Mode stock mis à jour : {server_sales_mode}', 'info')

            should_be_seller = ServerProtocol.is_seller_role(res.get('role', ''))
            if self.is_seller_mode != should_be_seller:
                self.is_seller_mode = should_be_seller
                current_pin = self.store.get('config').get('server_pin', '') if self.store.exists('config') else ''
                self.store.put(
                    'config',
                    ip=self.local_server_ip,
                    ext_ip=self.external_server_ip,
                    seller_mode=self.is_seller_mode,
                    server_pin=current_pin,
                )
                self.update_dashboard_layout()
                self.notify('Mode Vendeur activé (Sync)' if should_be_seller else 'Mode Admin activé (Sync)', 'info')

        UrlRequest(
            f'{self.api_base}/api/login',
            req_body=json.dumps({'username': user, 'password': pwd}),
            method='POST',
            on_success=on_silent_success,
        )

    def logout(self):
        def _perform_logout():
            if self.store.exists('credentials'):
                self.store.delete('credentials')
            self.apply_active_server()
            self.password_field.set_raw_value('')
            self.sm.current = 'login'

        if not self.is_server_reachable:
            self.logout_diag = self._ui_confirm_dialog(
                title='Attention : Hors Ligne',
                message=(
                    "Le serveur est inaccessible !\n"
                    "Si vous vous déconnectez maintenant, vous ne pourrez plus vous reconnecter "
                    "tant que la liaison avec le serveur n'est pas rétablie.\n\n"
                    "Voulez-vous vraiment continuer ?"
                ),
                confirm_text='SE DÉCONNECTER',
                icon='wifi-off',
                confirm_icon='logout',
                on_confirm=_perform_logout,
            )
        else:
            self.logout_diag = self._ui_confirm_dialog(
                title='Déconnexion',
                message='Voulez-vous vraiment vous déconnecter ?',
                confirm_text='DÉCONNECTER',
                icon='logout',
                confirm_icon='logout',
                accent_color=(0.82, 0.12, 0.12, 1),
                soft_bg=(0.96, 0.97, 0.99, 1),
                border_color=(0.88, 0.90, 0.94, 1),
                on_confirm=_perform_logout,
            )

    def open_magasin_selector(self, instance=None):
        data = self.store.get('servers_config')
        servers = data.get('list', [])
        active_index = data.get('active_index', 0)
        if len(servers) <= 1:
            return

        content = MDBoxLayout(orientation='vertical', size_hint_y=None, height=min(dp(620), Window.height * 0.86), spacing=dp(8), padding=[0, dp(2), 0, 0])

        def trigger_refresh(x=None):
            if getattr(self, 'is_refreshing_stores', False):
                return
            self.is_refreshing_stores = True
            if hasattr(self, 'btn_refresh_magasin'):
                self.btn_refresh_magasin.disabled = True
            for idx, lbl in self.store_status_labels.items():
                lbl.text = 'Vérif...'
                lbl.theme_text_color = 'Hint'
                icon = self.store_status_icons.get(idx)
                if icon:
                    icon.icon = 'wifi-sync'
                    icon.text_color = (0.5, 0.5, 0.5, 1)
            threading.Thread(target=self._check_stores_connection_bg, args=(servers,), daemon=True).start()

        header_tools = MDCard(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(40),
            radius=[11],
            elevation=0,
            md_bg_color=(0.94, 0.97, 1, 1),
            line_color=(0.80, 0.88, 0.97, 1),
            line_width=1,
            padding=[dp(12), 0, dp(5), 0],
            spacing=dp(8),
        )
        header_tools.add_widget(MDLabel(text='Actualiser l’état des serveurs', font_style='Caption', bold=True, theme_text_color='Secondary', pos_hint={'center_y': 0.5}))
        self.btn_refresh_magasin = self._ui_icon_pill(
            'refresh',
            (0.86, 0.92, 1, 1),
            (0.09, 0.44, 0.84, 1),
            on_release=trigger_refresh,
            size_dp=32,
            radius=9,
            icon_size='18sp',
        )
        header_tools.add_widget(self.btn_refresh_magasin)
        content.add_widget(header_tools)

        scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
        list_layout = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(7), padding=[dp(2), dp(2), dp(2), dp(4)])
        self.store_status_icons = {}
        self.store_status_labels = {}
        self.store_online_flags = {}

        indexed_servers = sorted(enumerate(servers), key=lambda item: str(item[1].get('name', '')).lower())
        for original_idx, srv in indexed_servers:
            is_active = original_idx == active_index
            card = MDCard(
                orientation='horizontal',
                padding=[dp(12), 0, dp(12), 0],
                spacing=dp(10),
                size_hint_y=None,
                height=dp(54),
                radius=[12],
                elevation=0,
                md_bg_color=(0.90, 0.95, 1, 1) if is_active else (0.985, 0.99, 1, 1),
                line_color=(0.09, 0.44, 0.84, 0.6) if is_active else (0.87, 0.89, 0.94, 1),
                line_width=1.3 if is_active else 1,
                ripple_behavior=True,
                on_release=lambda x, idx=original_idx: self._on_store_selected(idx),
            )
            pill = self._ui_icon_pill('wifi-sync', (0.92, 0.94, 0.97, 1), (0.5, 0.5, 0.5, 1), size_dp=34, radius=10, icon_size='19sp')
            self.store_status_icons[original_idx] = pill._ico
            self.store_online_flags[original_idx] = False
            card.add_widget(pill)

            card.add_widget(
                MDLabel(
                    text=self.fix_text(srv.get('name', 'Inconnu')),
                    bold=True,
                    font_style='Subtitle2',
                    font_size='14.5sp',
                    theme_text_color='Primary',
                    font_name='ArabicFont',
                    size_hint_x=1,
                    max_lines=1,
                    shorten=True,
                    shorten_from='right',
                    valign='middle',
                    pos_hint={'center_y': 0.5},
                )
            )
            lbl_status = MDLabel(
                text='Vérif...',
                font_style='Caption',
                font_size='12sp',
                bold=True,
                theme_text_color='Hint',
                halign='right',
                valign='middle',
                size_hint_x=None,
                width=dp(74),
                max_lines=1,
                pos_hint={'center_y': 0.5},
            )
            self.store_status_labels[original_idx] = lbl_status
            card.add_widget(lbl_status)

            if is_active:
                card.add_widget(MDIcon(icon='check-circle', theme_text_color='Custom', text_color=(0.09, 0.44, 0.84, 1), font_size='20sp', size_hint=(None, None), size=(dp(22), dp(22)), pos_hint={'center_y': 0.5}))
            list_layout.add_widget(card)

        scroll.add_widget(list_layout)
        content.add_widget(scroll)
        content.add_widget(self._ui_card_btn('ANNULER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), height=44, on_release=lambda x: self.dialog_select_magasin.dismiss()))

        self.dialog_select_magasin = MDDialog(
            title='Choisir un magasin',
            type='custom',
            content_cls=content,
            radius=[18, 18, 18, 18],
            buttons=[],
            size_hint=(0.95, None),
        )
        self._fit_dialog(self.dialog_select_magasin, top_pad=14, side_pad=12, bottom_pad=12, spacer_top=4)
        self.dialog_select_magasin.open()
        trigger_refresh()

    def _check_stores_connection_bg(self, servers):
        self.total_stores_to_check = len(servers)
        self.verified_stores_count = 0
        for index, srv in enumerate(servers):
            threading.Thread(target=self._fast_ping_thread, args=(index, srv), daemon=True).start()

        def _force_unlock(dt):
            self.is_refreshing_stores = False
            if hasattr(self, 'btn_refresh_magasin'):
                self.btn_refresh_magasin.disabled = False
            for idx, lbl in getattr(self, 'store_status_labels', {}).items():
                if lbl.text in ('Vérif...', 'Vérification...'):
                    self._update_store_status_ui(idx, False)

        self.force_unlock_event = Clock.schedule_once(_force_unlock, 3.5)

    def _fast_ping_thread(self, index: int, srv: dict):
        urls = ApiClient.candidate_urls(srv.get('local_ip', ''), srv.get('ext_ip', ''), '/api/ping')
        headers = ApiClient.build_headers(pin=srv.get('pin', ''), extra={'Connection': 'close'})
        is_online = False
        for url in urls:
            try:
                res = requests.get(url, headers=headers, timeout=1.5, verify=False)
                if res.status_code == 200:
                    is_online = True
                    break
            except Exception:
                continue
        Clock.schedule_once(lambda dt: self._handle_ping_result(index, is_online), 0)

    def _handle_ping_result(self, index: int, is_online: bool):
        self._update_store_status_ui(index, is_online)
        self.verified_stores_count = getattr(self, 'verified_stores_count', 0) + 1
        if self.verified_stores_count >= getattr(self, 'total_stores_to_check', 0):
            self.is_refreshing_stores = False
            if hasattr(self, 'btn_refresh_magasin'):
                self.btn_refresh_magasin.disabled = False
            if getattr(self, 'force_unlock_event', None):
                self.force_unlock_event.cancel()

    @mainthread
    def _update_store_status_ui(self, index: int, is_online: bool):
        if not getattr(self, 'dialog_select_magasin', None) or not self.dialog_select_magasin.parent:
            return
        self.store_online_flags[index] = is_online
        icon_w = self.store_status_icons.get(index)
        lbl_w = self.store_status_labels.get(index)
        if icon_w and lbl_w:
            icon_w.theme_text_color = 'Custom'
            if is_online:
                icon_w.icon = 'wifi'
                icon_w.text_color = (0.04, 0.62, 0.25, 1)
                lbl_w.text = 'En ligne'
                lbl_w.theme_text_color = 'Custom'
                lbl_w.text_color = (0.04, 0.62, 0.25, 1)
            else:
                icon_w.icon = 'wifi-off'
                icon_w.text_color = (0.82, 0.14, 0.14, 1)
                lbl_w.text = 'Hors ligne'
                lbl_w.theme_text_color = 'Error'

    def _on_store_selected(self, index: int):
        data = self.store.get('servers_config')
        if index == data.get('active_index', 0):
            if getattr(self, 'dialog_select_magasin', None):
                self.dialog_select_magasin.dismiss()
            return
        is_online = self.store_online_flags.get(index, False)
        self.store.put('servers_config', list=data.get('list', []), active_index=index)
        self.apply_active_server()
        if getattr(self, 'dialog_select_magasin', None):
            self.dialog_select_magasin.dismiss()
        if is_online:
            self.notify('Magasin sélectionné avec succès', 'success')
        else:
            self.notify('Attention : vous êtes passé en mode HORS LIGNE.', 'warning')

    def open_ip_settings(self, instance=None):
        if getattr(self, 'dialog', None):
            try:
                self.dialog.dismiss()
            except Exception:
                pass
            self.dialog = None

        wrapper = MDBoxLayout(
            orientation='vertical',
            spacing=dp(10),
            size_hint_y=None,
            height=min(dp(580), Window.height * 0.82),
            padding=[0, dp(2), 0, 0],
        )
        scroll_view = MDScrollView(size_hint_y=1, bar_width=dp(3))
        content = MDBoxLayout(
            orientation='vertical',
            spacing=dp(12),
            size_hint_y=None,
            adaptive_height=True,
            padding=[0, dp(2), dp(2), dp(6)],
        )

        def _make_section_card():
            return MDCard(
                orientation='vertical',
                padding=dp(12),
                spacing=dp(8),
                size_hint_y=None,
                adaptive_height=True,
                radius=[14],
                elevation=0,
                md_bg_color=(0.97, 0.98, 0.99, 1),
                line_color=(0.88, 0.90, 0.94, 1),
                line_width=1,
            )

        def _add_card_header(parent_card, icon_name: str, title_text: str):
            hdr = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint_y=None, height=dp(24))
            hdr.add_widget(MDIcon(icon=icon_name, theme_text_color='Custom', text_color=(0.09, 0.44, 0.84, 1), font_size='19sp', size_hint=(None, None), size=(dp(20), dp(20)), pos_hint={'center_y': 0.5}))
            hdr.add_widget(MDLabel(text=title_text, font_style='Caption', bold=True, theme_text_color='Custom', text_color=(0.09, 0.44, 0.84, 1), size_hint_x=1, pos_hint={'center_y': 0.5}))
            parent_card.add_widget(hdr)

        def _add_action_row(parent_card, title_txt: str, sub_txt: str, icon_name: str, icon_col, bg_col, cb, right_icon='chevron-right', title_col=None):
            row_card = MDCard(
                orientation='horizontal',
                padding=[dp(10), dp(8), dp(10), dp(8)],
                spacing=dp(10),
                size_hint_y=None,
                height=dp(58),
                radius=[11],
                elevation=0,
                md_bg_color=bg_col,
                line_color=(0.89, 0.91, 0.94, 1),
                line_width=1,
                ripple_behavior=True,
                on_release=cb,
            )
            row_card.add_widget(self._ui_icon_pill(icon_name, (icon_col[0], icon_col[1], icon_col[2], 0.12), icon_col, size_dp=36, icon_size='20sp'))
            t_box = MDBoxLayout(orientation='vertical', size_hint_x=1, size_hint_y=None, adaptive_height=True, pos_hint={'center_y': 0.5}, spacing=dp(2))
            t_box.add_widget(self._ui_wrap_label(title_txt, font_style='Subtitle2', bold=True, theme_color='Custom' if title_col else 'Primary', text_color=title_col, min_h=20))
            t_box.add_widget(self._ui_wrap_label(sub_txt, font_style='Caption', theme_color='Secondary', min_h=16))
            t_box.bind(height=lambda inst, val: setattr(row_card, 'height', max(dp(58), val + dp(16))))
            row_card.add_widget(t_box)
            row_card.add_widget(MDIcon(icon=right_icon, theme_text_color='Hint', font_size='21sp', size_hint=(None, None), size=(dp(22), dp(22)), pos_hint={'center_y': 0.5}))
            parent_card.add_widget(row_card)

        def _add_checkbox_row(parent_card, label_txt: str, active_val: bool, cb):
            row = MDBoxLayout(orientation='horizontal', size_hint_y=None, adaptive_height=True, padding=[dp(6), dp(2), 0, dp(2)], spacing=dp(8))
            lbl = self._ui_wrap_label(label_txt, font_style='Body2', theme_color='Primary', min_h=24)
            lbl.pos_hint = {'center_y': 0.5}
            chk = MDCheckbox(active=active_val, size_hint=(None, None), size=(dp(40), dp(40)), pos_hint={'center_y': 0.5})
            chk.bind(active=cb)
            row.add_widget(lbl)
            row.add_widget(chk)
            parent_card.add_widget(row)

        status, days_left = self.check_license_validity()
        device_id = self.get_device_id()
        if status == 'ACTIVATED':
            activ_key = hashlib.sha256(f'magpro_mobile_v6_{device_id}_secure_key'.encode()).hexdigest()
            lic_card = MDCard(
                orientation='vertical',
                padding=dp(14),
                spacing=dp(6),
                size_hint_y=None,
                adaptive_height=True,
                md_bg_color=(0.93, 0.98, 0.94, 1),
                line_color=(0.72, 0.89, 0.76, 1),
                line_width=1.1,
                radius=[14],
                elevation=0,
                ripple_behavior=True,
                on_release=lambda inst: self.copy_to_clipboard(activ_key),
            )
            top_row = MDBoxLayout(orientation='horizontal', adaptive_height=True, spacing=dp(10))
            top_row.add_widget(MDIcon(icon='shield-check', theme_text_color='Custom', text_color=(0.04, 0.62, 0.24, 1), font_size='24sp', size_hint=(None, None), size=(dp(26), dp(26)), pos_hint={'center_y': 0.5}))
            top_row.add_widget(self._ui_wrap_label('Licence Activée', font_style='Subtitle1', bold=True, theme_color='Custom', text_color=(0.04, 0.56, 0.22, 1), min_h=22))
            top_row.add_widget(MDIcon(icon='content-copy', theme_text_color='Custom', text_color=(0.04, 0.56, 0.22, 1), font_size='18sp', size_hint=(None, None), size=(dp(20), dp(20)), pos_hint={'center_y': 0.5}))
            lic_card.add_widget(top_row)
            lic_card.add_widget(self._ui_wrap_label("Clé d'activation (appuyez pour copier) :", font_style='Caption', theme_color='Secondary', min_h=16))
            lic_card.add_widget(self._ui_wrap_label(activ_key, font_style='Caption', bold=True, theme_color='Primary', min_h=18, font_name='Roboto'))
        else:
            lic_card = MDCard(
                orientation='vertical',
                padding=dp(14),
                spacing=dp(6),
                size_hint_y=None,
                adaptive_height=True,
                md_bg_color=(1, 0.96, 0.90, 1),
                line_color=(0.94, 0.80, 0.62, 1),
                line_width=1.1,
                radius=[14],
                elevation=0,
                ripple_behavior=True,
                on_release=lambda inst: self.copy_to_clipboard(device_id),
            )
            top_row = MDBoxLayout(orientation='horizontal', adaptive_height=True, spacing=dp(10))
            top_row.add_widget(MDIcon(icon='shield-alert', theme_text_color='Custom', text_color=(0.88, 0.45, 0, 1), font_size='24sp', size_hint=(None, None), size=(dp(26), dp(26)), pos_hint={'center_y': 0.5}))
            top_row.add_widget(self._ui_wrap_label(f'Essai gratuit : {days_left} jour(s) restant(s)', font_style='Subtitle1', bold=True, theme_color='Custom', text_color=(0.85, 0.42, 0, 1), min_h=22))
            top_row.add_widget(MDIcon(icon='content-copy', theme_text_color='Custom', text_color=(0.85, 0.42, 0, 1), font_size='18sp', size_hint=(None, None), size=(dp(20), dp(20)), pos_hint={'center_y': 0.5}))
            lic_card.add_widget(top_row)
            lic_card.add_widget(self._ui_wrap_label("ID de l'appareil (appuyez pour copier) :", font_style='Caption', theme_color='Secondary', min_h=16))
            lic_card.add_widget(self._ui_wrap_label(device_id, font_style='Caption', bold=True, theme_color='Primary', min_h=18, font_name='Roboto'))
        content.add_widget(lic_card)

        if not self.is_seller_mode:
            data = self.store.get('servers_config')
            servers = data.get('list', [])
            active_idx = data.get('active_index', 0)
            active_name = (
                servers[active_idx].get('name', 'Magasin Principal')
                if servers and active_idx < len(servers)
                else 'Aucun'
            )
            store_card = _make_section_card()
            _add_card_header(store_card, 'store-cog', 'MAGASINS & SERVEURS')
            _add_action_row(
                store_card,
                'Gestion des Magasins',
                self.fix_text(f'Actif : {active_name}'),
                'store',
                (0.09, 0.44, 0.84, 1),
                (0.94, 0.97, 1, 1),
                lambda x: [self.dialog.dismiss(), self.open_stores_list_dialog()],
            )
            content.add_widget(store_card)

        printer_conf = self.store.get('printer_config') if self.store.exists('printer_config') else {'name': 'Non configurée', 'mac': '', 'auto': True, 'auto_server': False}
        p_name = printer_conf.get('name') or 'Non configurée'
        printer_card = _make_section_card()
        _add_card_header(printer_card, 'printer', 'IMPRIMANTE (BLUETOOTH / SERVEUR)')
        _add_action_row(
            printer_card,
            'Configurer Imprimante',
            f'Actuelle : {p_name}',
            'printer-wireless',
            (0.09, 0.44, 0.84, 1),
            (1, 1, 1, 1),
            lambda x: [self.dialog.dismiss(), self.open_bluetooth_selector(x)],
        )
        _add_action_row(
            printer_card,
            "Oublier l'imprimante",
            "Dissocier l'appareil actuel",
            'printer-off',
            (0.82, 0.14, 0.14, 1),
            (1, 0.95, 0.95, 1),
            self.clear_printer_selection,
            title_col=(0.82, 0.14, 0.14, 1),
        )
        _add_checkbox_row(printer_card, 'Impression auto (Bluetooth 80 mm)', printer_conf.get('auto', True), self.toggle_auto_print_setting)
        printer_card.add_widget(MDSeparator(height=dp(1), color=(0.9, 0.91, 0.94, 1)))
        _add_checkbox_row(printer_card, 'Impression auto depuis le serveur (PC)', printer_conf.get('auto_server', False), self.toggle_auto_server_print_setting)
        content.add_widget(printer_card)

        gps_card = _make_section_card()
        _add_card_header(gps_card, 'crosshairs-gps', 'LOCALISATION (GPS) & AFFICHAGE')
        gps_enabled = self.store.get('gps_config').get('enabled', True) if self.store.exists('gps_config') else True
        screen_keep_on = self.store.get('screen_config').get('keep_on', True) if self.store.exists('screen_config') else True
        _add_checkbox_row(gps_card, 'Activer le suivi GPS en arrière-plan', gps_enabled, self.toggle_gps_setting)
        gps_card.add_widget(MDSeparator(height=dp(1), color=(0.9, 0.91, 0.94, 1)))
        _add_checkbox_row(gps_card, "Garder l'écran allumé (Requis pour GPS)", screen_keep_on, lambda inst, val: self.set_screen_keep_alive(val))
        content.add_widget(gps_card)

        update_card = MDCard(
            orientation='horizontal',
            padding=[dp(12), dp(10)],
            spacing=dp(12),
            size_hint_y=None,
            height=dp(60),
            radius=[14],
            elevation=0,
            md_bg_color=(0.92, 0.97, 0.97, 1),
            line_color=(0.76, 0.89, 0.89, 1),
            line_width=1,
            ripple_behavior=True,
            on_release=lambda x: [self.dialog.dismiss(), webbrowser.open('https://vendeur.magpro-soft.com/')],
        )
        update_card.add_widget(self._ui_icon_pill('cloud-download', (0.08, 0.55, 0.55, 0.14), (0.08, 0.55, 0.55, 1), size_dp=38, icon_size='22sp'))
        upd_txt = MDBoxLayout(orientation='vertical', size_hint_x=1, size_hint_y=None, adaptive_height=True, pos_hint={'center_y': 0.5}, spacing=dp(2))
        upd_txt.add_widget(self._ui_wrap_label("Mise à jour de l'application", font_style='Subtitle2', bold=True, theme_color='Primary', min_h=20))
        upd_txt.add_widget(self._ui_wrap_label(f'Version actuelle : {APP_VERSION} • © {COPYRIGHT_YEAR}', font_style='Caption', theme_color='Secondary', min_h=16))
        upd_txt.bind(height=lambda inst, val: setattr(update_card, 'height', max(dp(60), val + dp(20))))
        update_card.add_widget(upd_txt)
        update_card.add_widget(MDIcon(icon='open-in-new', theme_text_color='Hint', font_size='20sp', size_hint=(None, None), size=(dp(22), dp(22)), pos_hint={'center_y': 0.5}))
        content.add_widget(update_card)

        scroll_view.add_widget(content)
        wrapper.add_widget(scroll_view)
        wrapper.add_widget(self._ui_card_btn('FERMER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), height=46, on_release=lambda x: self.dialog.dismiss()))

        self.dialog = MDDialog(
            title='Paramètres & Configuration',
            type='custom',
            content_cls=wrapper,
            radius=[18, 18, 18, 18],
            buttons=[],
            size_hint=(0.96, None),
        )
        self._fit_dialog(self.dialog)
        self.dialog.open()

    def toggle_auto_print_setting(self, instance, value: bool):
        conf = self.store.get('printer_config') if self.store.exists('printer_config') else {}
        self.store.put('printer_config', name=conf.get('name', ''), mac=conf.get('mac', ''), auto=value, auto_server=conf.get('auto_server', False))

    def toggle_auto_server_print_setting(self, instance, value: bool):
        conf = self.store.get('printer_config') if self.store.exists('printer_config') else {}
        self.store.put('printer_config', name=conf.get('name', ''), mac=conf.get('mac', ''), auto=conf.get('auto', True), auto_server=value)

    def toggle_gps_setting(self, instance, value: bool):
        self.store.put('gps_config', enabled=value)
        if value:
            self.notify('Suivi GPS activé', 'success')
            self.start_gps_service()
        else:
            self.notify('Suivi GPS désactivé', 'info')
            self.stop_gps_service()

    def open_stores_list_dialog(self, instance=None):
        if getattr(self, 'stores_dialog', None):
            self.stores_dialog.dismiss()
        data = self.store.get('servers_config')
        servers = data.get('list', [])
        active_idx = data.get('active_index', 0)

        content = MDBoxLayout(
            orientation='vertical',
            spacing=dp(8),
            size_hint_y=None,
            height=min(dp(640), Window.height * 0.86),
            padding=[0, dp(2), 0, 0],
        )
        scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
        stores_layout = MDBoxLayout(
            orientation='vertical',
            adaptive_height=True,
            spacing=dp(7),
            padding=[dp(2), dp(2), dp(2), dp(4)],
        )

        self.mgr_status_icons = {}
        self.mgr_status_labels = {}

        def _select_store(idx: int):
            if getattr(self, 'stores_dialog', None):
                self.stores_dialog.dismiss()
            cfg = self.store.get('servers_config')
            self.store.put('servers_config', list=cfg.get('list', []), active_index=idx)
            self.apply_active_server()
            self.notify('Magasin actif mis à jour', 'success')

        for original_idx, srv in sorted(enumerate(servers), key=lambda item: str(item[1].get('name', '')).lower()):
            is_active = original_idx == active_idx
            card = MDCard(
                orientation='horizontal',
                size_hint_y=None,
                height=dp(54),
                padding=[dp(10), 0, dp(8), 0],
                spacing=dp(9),
                radius=[12],
                md_bg_color=(0.90, 0.97, 0.92, 1) if is_active else (0.985, 0.99, 1, 1),
                line_color=(0.04, 0.62, 0.25, 0.5) if is_active else (0.87, 0.89, 0.94, 1),
                line_width=1.2 if is_active else 1,
                elevation=0,
                ripple_behavior=True,
                on_release=lambda x, idx=original_idx: _select_store(idx),
            )
            pill = self._ui_icon_pill('wifi-sync', (0.92, 0.94, 0.97, 1), (0.5, 0.5, 0.5, 1), size_dp=34, radius=10, icon_size='19sp')
            self.mgr_status_icons[original_idx] = pill._ico
            card.add_widget(pill)

            card.add_widget(
                MDLabel(
                    text=self.fix_text(srv.get('name', f'Magasin {original_idx + 1}')),
                    bold=True,
                    font_style='Subtitle2',
                    font_size='14.5sp',
                    theme_text_color='Primary',
                    font_name='ArabicFont',
                    size_hint_x=1,
                    max_lines=1,
                    shorten=True,
                    shorten_from='right',
                    valign='middle',
                    pos_hint={'center_y': 0.5},
                )
            )
            lbl_stat = MDLabel(
                text='Vérif...',
                font_style='Caption',
                font_size='12sp',
                bold=True,
                theme_text_color='Hint',
                halign='right',
                valign='middle',
                size_hint_x=None,
                width=dp(68),
                max_lines=1,
                pos_hint={'center_y': 0.5},
            )
            self.mgr_status_labels[original_idx] = lbl_stat
            card.add_widget(lbl_stat)

            if is_active:
                card.add_widget(MDIcon(icon='check-circle', theme_text_color='Custom', text_color=(0.04, 0.62, 0.25, 1), font_size='20sp', size_hint=(None, None), size=(dp(22), dp(22)), pos_hint={'center_y': 0.5}))

            card.add_widget(
                self._ui_icon_pill(
                    'pencil-outline',
                    (0.90, 0.95, 1, 1),
                    (0.09, 0.44, 0.84, 1),
                    on_release=lambda x, idx=original_idx: [self.stores_dialog.dismiss(), self.open_edit_server_dialog(idx)],
                    size_dp=34,
                    radius=10,
                    icon_size='18sp',
                )
            )
            stores_layout.add_widget(card)

        scroll.add_widget(stores_layout)
        content.add_widget(scroll)
        content.add_widget(
            self._ui_card_btn(
                'Ajouter un magasin',
                (0.09, 0.44, 0.84, 1),
                icon='plus-circle-outline',
                height=44,
                elevation=1,
                on_release=lambda x: [self.stores_dialog.dismiss(), self.open_edit_server_dialog(None)],
            )
        )
        btns = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint=(1, None), height=dp(42))
        btns.add_widget(self._ui_card_btn('RETOUR', (0.92, 0.93, 0.95, 1), text_color=(0.09, 0.44, 0.84, 1), size_hint_x=0.5, height=42, on_release=lambda x: [self.stores_dialog.dismiss(), self.open_ip_settings()]))
        btns.add_widget(self._ui_card_btn('FERMER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), size_hint_x=0.5, height=42, on_release=lambda x: self.stores_dialog.dismiss()))
        content.add_widget(btns)

        self.stores_dialog = MDDialog(
            title='Mes Magasins',
            type='custom',
            content_cls=content,
            radius=[18, 18, 18, 18],
            buttons=[],
            size_hint=(0.95, None),
        )
        self._fit_dialog(self.stores_dialog, top_pad=14, side_pad=12, bottom_pad=12, spacer_top=4)
        self.stores_dialog.open()

        def _ping_one(idx: int, srv: dict):
            urls = ApiClient.candidate_urls(srv.get('local_ip', ''), srv.get('ext_ip', ''), '/api/ping')
            hdrs = ApiClient.build_headers(pin=srv.get('pin', ''), extra={'Connection': 'close'})
            online = False
            for u in urls:
                try:
                    r = requests.get(u, headers=hdrs, timeout=1.5, verify=False)
                    if r.status_code == 200:
                        online = True
                        break
                except Exception:
                    continue

            def _apply(dt):
                if not getattr(self, 'stores_dialog', None) or not self.stores_dialog.parent:
                    return
                ic = self.mgr_status_icons.get(idx)
                lb = self.mgr_status_labels.get(idx)
                if ic and lb:
                    ic.theme_text_color = 'Custom'
                    if online:
                        ic.icon = 'wifi'
                        ic.text_color = (0.04, 0.62, 0.25, 1)
                        lb.text = 'En ligne'
                        lb.theme_text_color = 'Custom'
                        lb.text_color = (0.04, 0.62, 0.25, 1)
                    else:
                        ic.icon = 'wifi-off'
                        ic.text_color = (0.82, 0.14, 0.14, 1)
                        lb.text = 'Hors ligne'
                        lb.theme_text_color = 'Error'

            Clock.schedule_once(_apply, 0)

        for idx, srv in enumerate(servers):
            threading.Thread(target=_ping_one, args=(idx, srv), daemon=True).start()

    def open_edit_server_dialog(self, index):
        if getattr(self, 'dialog_edit_srv', None):
            self.dialog_edit_srv.dismiss()

        is_new = index is None
        srv_name, srv_local, srv_ext, srv_pin = '', '192.168.1.100', '', ''
        if not is_new:
            servers = self.store.get('servers_config').get('list', [])
            srv = servers[index]
            srv_name = srv.get('name', '')
            srv_local = srv.get('local_ip', '192.168.1.100')
            srv_ext = srv.get('ext_ip', '')
            srv_pin = srv.get('pin', '')

        wrapper = MDBoxLayout(
            orientation='vertical',
            spacing=dp(10),
            size_hint_y=None,
            height=min(dp(540), Window.height * 0.78),
            padding=[0, dp(2), 0, 0],
        )
        scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, adaptive_height=True, padding=[0, dp(2), dp(2), dp(6)])

        card_id = self._ui_section_card((1, 1, 1, 1), (0.88, 0.90, 0.94, 1), 'store-outline', 'Identité du Magasin')
        self.field_srv_name = SmartTextField(text=srv_name, hint_text='Nom du magasin *', icon_right='store')
        card_id.add_widget(self.field_srv_name)
        content.add_widget(card_id)

        card_net = self._ui_section_card((0.96, 0.98, 1, 1), (0.82, 0.89, 0.97, 1), 'server-network', 'Connexion Réseau')
        self.field_srv_local = MDTextField(text=srv_local, hint_text='IP Locale (Wi-Fi)', icon_right='router-wireless')
        self.field_srv_ext = MDTextField(text=srv_ext, hint_text='Domaine ou IP Externe', icon_right='web')
        card_net.add_widget(self.field_srv_local)
        card_net.add_widget(self.field_srv_ext)
        content.add_widget(card_net)

        initial_has_ext = bool(srv_ext.strip())
        self.pin_container = MDBoxLayout(
            orientation='vertical',
            size_hint_y=None,
            height=dp(116) if initial_has_ext else 0,
            opacity=1 if initial_has_ext else 0,
            disabled=not initial_has_ext,
        )
        pin_card = self._ui_section_card((1, 0.97, 0.91, 1), (0.94, 0.82, 0.64, 1), 'shield-lock-outline', 'Sécurité Accès Externe', icon_color=(0.78, 0.45, 0.05, 1))
        self.field_srv_pin = MDTextField(
            text=srv_pin,
            hint_text='Code PIN du Serveur',
            password=True,
            icon_right='lock',
            size_hint_x=1,
            disabled=not initial_has_ext,
        )
        pin_card.add_widget(self.field_srv_pin)
        if initial_has_ext:
            self.pin_container.add_widget(pin_card)
        content.add_widget(self.pin_container)

        scroll.add_widget(content)
        wrapper.add_widget(scroll)

        def _check_ext_ip(inst, text):
            has_ext = bool(text.strip())
            if has_ext:
                if pin_card.parent is None:
                    self.pin_container.add_widget(pin_card)
                self.pin_container.disabled = False
                self.field_srv_pin.disabled = False
                if self.pin_container.height == 0:
                    Animation.cancel_all(self.pin_container)
                    Animation(height=dp(116), opacity=1, d=0.2).start(self.pin_container)
            else:
                self.field_srv_pin.disabled = True
                self.pin_container.disabled = True
                self.field_srv_pin.text = ''
                if self.pin_container.height > 0:
                    Animation.cancel_all(self.pin_container)
                    anim = Animation(height=0, opacity=0, d=0.18)

                    def _remove_pin_card(*args):
                        if not self.field_srv_ext.text.strip() and pin_card.parent is self.pin_container:
                            self.pin_container.remove_widget(pin_card)

                    anim.bind(on_complete=_remove_pin_card)
                    anim.start(self.pin_container)
                elif pin_card.parent is self.pin_container:
                    self.pin_container.remove_widget(pin_card)

        self.field_srv_ext.bind(text=_check_ext_ip)

        btns = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint=(1, None), height=dp(48))
        btns.add_widget(
            self._ui_card_btn(
                'ANNULER',
                (0.92, 0.93, 0.95, 1),
                text_color=(0.35, 0.35, 0.4, 1),
                size_hint_x=0.38 if not is_new else 0.40,
                on_release=lambda x: [self.dialog_edit_srv.dismiss(), self.open_stores_list_dialog()],
            )
        )
        if not is_new:
            btns.add_widget(
                self._ui_icon_pill(
                    'trash-can-outline',
                    (1, 0.92, 0.92, 1),
                    (0.82, 0.12, 0.12, 1),
                    on_release=lambda x: self.delete_server_config(index),
                    border_color=(0.94, 0.74, 0.74, 1),
                    size_dp=48,
                    radius=12,
                )
            )
        btns.add_widget(
            self._ui_card_btn(
                'ENREGISTRER',
                (0.0, 0.62, 0.25, 1),
                icon='check-circle-outline',
                size_hint_x=0.62 if not is_new else 0.60,
                elevation=1,
                on_release=lambda x: self.save_server_config(index),
            )
        )
        wrapper.add_widget(btns)

        self.dialog_edit_srv = MDDialog(
            title='Nouveau Magasin' if is_new else f'Modifier : {self.fix_text(srv_name)}',
            type='custom',
            content_cls=wrapper,
            size_hint=(0.94, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.dialog_edit_srv)
        self.dialog_edit_srv.open()
        Clock.schedule_once(lambda dt: setattr(self.field_srv_name, 'focus', True), 0.3)

    def save_server_config(self, index):
        name = self.field_srv_name.get_value().strip()
        local_ip = self.field_srv_local.text.strip()
        ext_ip = self.field_srv_ext.text.strip()
        pin = self.field_srv_pin.text.strip()
        if not name:
            self.notify('Le nom du magasin est obligatoire', 'error')
            return
        if not local_ip and not ext_ip:
            self.notify('Veuillez saisir au moins une adresse IP ou un domaine', 'error')
            return
        new_srv = {'name': name, 'local_ip': local_ip, 'ext_ip': ext_ip, 'pin': pin}
        data = self.store.get('servers_config')
        servers = list(data.get('list', []))
        if index is None:
            servers.append(new_srv)
            idx_to_select = len(servers) - 1
        else:
            servers[index] = new_srv
            idx_to_select = data.get('active_index', 0)
        self.store.put('servers_config', list=servers, active_index=idx_to_select)
        self.apply_active_server()
        self.notify('Configuration sauvegardée', 'success')
        self.dialog_edit_srv.dismiss()
        self.open_stores_list_dialog()

    def delete_server_config(self, index: int):
        data = self.store.get('servers_config')
        servers = list(data.get('list', []))
        active_idx = data.get('active_index', 0)
        if len(servers) <= 1:
            self.notify('Impossible de supprimer le seul magasin', 'error')
            return
        del servers[index]
        if active_idx == index:
            active_idx = 0
        elif active_idx > index:
            active_idx -= 1
        self.store.put('servers_config', list=servers, active_index=active_idx)
        self.apply_active_server()
        self.notify('Magasin supprimé', 'success')
        self.dialog_edit_srv.dismiss()
        self.open_stores_list_dialog()

    def _build_dashboard_screen(self):
        screen = MDScreen(name='dashboard')
        screen.md_bg_color = (0.91, 0.94, 0.98, 1)
        layout = MDBoxLayout(orientation='vertical')

        self.dash_toolbar = MDCard(
            orientation='vertical',
            size_hint=(1, None),
            height=dp(106),
            radius=[0, 0, 20, 20],
            elevation=3,
            md_bg_color=(0.05, 0.32, 0.76, 1),
            padding=[dp(12), dp(8), dp(12), dp(10)],
            spacing=dp(8),
        )

        top_bar = MDBoxLayout(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(42),
            spacing=dp(8),
        )

        btn_history = MDCard(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(40),
            adaptive_width=True,
            radius=[20],
            elevation=0,
            md_bg_color=(1, 1, 1, 0.18),
            line_color=(1, 1, 1, 0.28),
            line_width=1,
            ripple_behavior=True,
            padding=[dp(12), 0, dp(14), 0],
            spacing=dp(6),
            pos_hint={'center_y': 0.5},
            on_release=lambda x: self.show_pending_dialog(),
        )
        btn_history.add_widget(MDIcon(icon='history', font_size='20sp', size_hint=(None, None), size=(dp(22), dp(22)), halign='center', valign='middle', pos_hint={'center_y': 0.5}, theme_text_color='Custom', text_color=(1, 1, 1, 1)))
        btn_history.add_widget(MDLabel(text='HISTORIQUE', bold=True, font_size='12sp', theme_text_color='Custom', text_color=(1, 1, 1, 1), adaptive_width=True, valign='middle', pos_hint={'center_y': 0.5}))
        top_bar.add_widget(btn_history)

        top_bar.add_widget(MDBoxLayout())

        actions_hdr = MDBoxLayout(orientation='horizontal', adaptive_width=True, spacing=dp(6), pos_hint={'center_y': 0.5})
        actions_hdr.add_widget(self._ui_icon_pill('map', (1, 1, 1, 0.16), (1, 1, 1, 1), on_release=lambda x: self.open_delivery_map(), size_dp=38, radius=19, icon_size='20sp'))
        actions_hdr.add_widget(self._ui_icon_pill('logout', (0.86, 0.16, 0.18, 1), (1, 1, 1, 1), on_release=lambda x: self.logout(), size_dp=38, radius=19, icon_size='20sp', border_color=(1, 1, 1, 0.30)))
        top_bar.add_widget(actions_hdr)
        self.dash_toolbar.add_widget(top_bar)

        store_banner = MDCard(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(38),
            radius=[12],
            elevation=0,
            md_bg_color=(1, 1, 1, 0.07),
            line_color=(1, 1, 1, 0.15),
            line_width=1,
            padding=[dp(10), 0, dp(10), 0],
            spacing=dp(8),
        )
        store_icon_badge = self._ui_icon_pill(
            'store-check',
            (1, 1, 1, 0.14),
            (1, 1, 1, 1),
            size_dp=26,
            radius=13,
            icon_size='16sp',
        )
        self.lbl_dash_store_name = MDLabel(
            text='MagPro',
            bold=True,
            font_size='14.5sp',
            font_name='ArabicFont',
            theme_text_color='Custom',
            text_color=(1, 1, 1, 1),
            halign='center',
            valign='middle',
            max_lines=1,
            shorten=False,
            shorten_from='right',
            size_hint=(None, None),
            height=dp(24),
            pos_hint={'center_y': 0.5},
        )

        def _sync_store_banner_fit(*_):
            if store_banner.width <= 0:
                return
            pad_x = dp(20)
            ico_w = store_icon_badge.width + store_banner.spacing
            max_lbl_w = max(dp(20), store_banner.width - pad_x - ico_w)
            self.lbl_dash_store_name.text_size = (None, None)
            self.lbl_dash_store_name.texture_update()
            nat_w, nat_h = self.lbl_dash_store_name.texture_size
            self.lbl_dash_store_name.height = max(dp(22), nat_h)
            if nat_w > max_lbl_w:
                self.lbl_dash_store_name.width = max_lbl_w
                self.lbl_dash_store_name.text_size = (max_lbl_w, None)
                self.lbl_dash_store_name.shorten = True
            else:
                self.lbl_dash_store_name.width = nat_w
                self.lbl_dash_store_name.text_size = (None, None)
                self.lbl_dash_store_name.shorten = False

        store_banner.bind(width=_sync_store_banner_fit)
        self.lbl_dash_store_name.bind(text=_sync_store_banner_fit)
        Clock.schedule_once(_sync_store_banner_fit, 0)

        store_banner.add_widget(MDBoxLayout())
        store_banner.add_widget(store_icon_badge)
        store_banner.add_widget(self.lbl_dash_store_name)
        store_banner.add_widget(MDBoxLayout())
        self.dash_toolbar.add_widget(store_banner)

        layout.add_widget(self.dash_toolbar)
        scroll = MDScrollView()
        self.main_dash_content = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(16), padding=dp(14))
        self.buttons_container = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(16))
        self.main_dash_content.add_widget(self.buttons_container)

        self.stats_card_container = MDCard(
            orientation='vertical',
            size_hint_y=None,
            adaptive_height=True,
            padding=dp(15),
            radius=[20],
            elevation=2,
            md_bg_color=(0.95, 0.94, 0.99, 1),
        )
        self.main_dash_content.add_widget(self.stats_card_container)
        scroll.add_widget(self.main_dash_content)
        layout.add_widget(scroll)
        screen.add_widget(layout)
        return screen

    def _create_dash_btn(self, icon: str, text: str, bg_color, icon_color, action):
        card = MDCard(
            orientation='vertical',
            padding=[dp(8), dp(12), dp(8), dp(10)],
            spacing=dp(8),
            radius=[16],
            ripple_behavior=True,
            on_release=action,
            md_bg_color=bg_color,
            line_color=(0, 0, 0, 0.06),
            line_width=1,
            elevation=1,
            size_hint_y=None,
            height=dp(106),
        )
        badge = self._ui_icon_pill(icon, (1, 1, 1, 0.85), icon_color, size_dp=50, radius=25, icon_size='30sp')
        badge.pos_hint = {'center_x': 0.5}
        card.add_widget(badge)
        lbl = MDLabel(
            text=text,
            halign='center',
            valign='middle',
            bold=True,
            font_size='12.5sp',
            theme_text_color='Custom',
            text_color=(0.15, 0.17, 0.22, 1),
            size_hint=(1, None),
            height=dp(26),
            max_lines=1,
            shorten=False,
        )

        def _fit_dash_label(*_):
            if card.width <= 0:
                return
            max_w = max(dp(20), card.width - dp(16))
            cur_sp = 12.5
            min_sp = 9.5
            lbl.shorten = False
            lbl.text_size = (None, None)
            lbl.font_size = f'{cur_sp}sp'
            lbl.texture_update()
            while lbl.texture_size[0] > max_w and cur_sp > min_sp:
                cur_sp = max(min_sp, cur_sp - 0.5)
                lbl.font_size = f'{cur_sp}sp'
                lbl.texture_update()
            lbl.text_size = (max_w, dp(26))
            if lbl.texture_size[0] > max_w:
                lbl.shorten = True
                lbl.shorten_from = 'right'

        card.bind(width=_fit_dash_label)
        Clock.schedule_once(_fit_dash_label, 0)
        card.add_widget(lbl)
        return card

    def update_dashboard_layout(self):
        if not getattr(self, 'buttons_container', None) or not getattr(self, 'stats_card_container', None):
            return
        if getattr(self, '_updating_dashboard_ui', False):
            return
        self._updating_dashboard_ui = True
        try:
            self.buttons_container.clear_widgets()

            c_bv = ((0.88, 0.97, 0.9, 1), (0.08, 0.58, 0.2, 1))
            c_ba = ((1.0, 0.94, 0.84, 1), (0.88, 0.4, 0.0, 1))
            c_fc = ((0.88, 0.94, 1.0, 1), (0.0, 0.32, 0.75, 1))
            c_ff = ((0.98, 0.88, 0.88, 1), (0.72, 0.1, 0.2, 1))
            c_fp = ((0.94, 0.88, 1.0, 1), (0.5, 0.1, 0.65, 1))
            c_dp = ((0.85, 0.97, 0.97, 1), (0.0, 0.5, 0.5, 1))
            c_bs = ((0.95, 0.92, 0.88, 1), (0.5, 0.3, 0.1, 1))
            c_be = ((0.9, 0.91, 0.99, 1), (0.2, 0.25, 0.72, 1))
            c_rc = ((1.0, 0.86, 0.86, 1), (0.85, 0.05, 0.05, 1))
            c_rf = ((1.0, 0.89, 0.95, 1), (0.78, 0.1, 0.5, 1))
            c_tr = ((0.91, 0.94, 0.97, 1), (0.28, 0.38, 0.48, 1))
            c_pr = ((1.0, 0.96, 0.84, 1), (0.72, 0.55, 0.0, 1))
            c_cl = ((0.86, 0.95, 1.0, 1), (0.0, 0.55, 0.78, 1))
            c_fo = ((0.96, 0.93, 0.9, 1), (0.58, 0.38, 0.2, 1))
            c_de = ((0.99, 0.88, 0.88, 1), (0.8, 0.05, 0.05, 1))
            c_ca = ((0.95, 0.86, 0.96, 1), (0.6, 0.0, 0.42, 1))

            is_truck_mode = self.user_sales_mode == LOC_TRUCK
            servers_raw = (
                self.store.get('servers_config').get('list', [])
                if (self.store and self.store.exists('servers_config'))
                else []
            )
            valid_stores = [
                s for s in (servers_raw if isinstance(servers_raw, list) else [])
                if isinstance(s, dict)
                and (
                    str(s.get('local_ip', '')).strip()
                    or str(s.get('ext_ip', '')).strip()
                    or str(s.get('name', '')).strip()
                )
            ]
            has_multiple_stores = len(valid_stores) > 1

            ops_card = MDCard(
                orientation='vertical',
                padding=[dp(12), dp(12)],
                spacing=dp(10),
                radius=[20],
                md_bg_color=(0.99, 0.995, 1.0, 1),
                line_color=(0.78, 0.86, 0.96, 1),
                line_width=1.1,
                elevation=2,
                size_hint_y=None,
                adaptive_height=True,
            )

            if self.is_seller_mode:
                ops_card.add_widget(self._create_dash_btn('cart', 'BON DE VENTE', c_bv[0], c_bv[1], lambda x: self.open_mode('sale')))
                if is_truck_mode:
                    ops_card.add_widget(self._create_dash_btn('truck-delivery', 'DEMANDE DE STOCK', (0.86, 0.93, 1, 1), (0.09, 0.44, 0.84, 1), lambda x: self.open_mode('request_stock')))
                grid = MDGridLayout(cols=2, spacing=dp(10), adaptive_height=True)
                grid.add_widget(self._create_dash_btn('keyboard-return', 'RETOUR CLIENT', c_rc[0], c_rc[1], lambda x: self.open_mode('return_sale')))
                grid.add_widget(self._create_dash_btn('account-group', 'CLIENTS', c_cl[0], c_cl[1], lambda x: self.open_entity_manager('account')))
                ops_card.add_widget(grid)
                ops_card.add_widget(self._create_dash_btn('book-open-page-variant', 'CATALOGUE', c_ca[0], c_ca[1], self.open_catalogue_browser))
            else:
                grid = MDGridLayout(cols=2, spacing=dp(10), adaptive_height=True)
                grid.add_widget(self._create_dash_btn('cart', 'BON DE VENTE', c_bv[0], c_bv[1], lambda x: self.open_mode('sale')))
                grid.add_widget(self._create_dash_btn('truck', "BON D'ACHAT", c_ba[0], c_ba[1], lambda x: self.open_mode('purchase')))
                grid.add_widget(self._create_dash_btn('file-document', 'FACTURE VENTE', c_fc[0], c_fc[1], lambda x: self.open_mode('invoice_sale')))
                grid.add_widget(self._create_dash_btn('file-document-edit', 'FACTURE ACHAT', c_ff[0], c_ff[1], lambda x: self.open_mode('invoice_purchase')))
                grid.add_widget(self._create_dash_btn('file-document-outline', 'FACTURE PROFORMA', c_fp[0], c_fp[1], lambda x: self.open_mode('proforma')))
                grid.add_widget(self._create_dash_btn('clipboard-list', 'BON DE COMMANDE', c_dp[0], c_dp[1], lambda x: self.open_mode('order_purchase')))
                grid.add_widget(self._create_dash_btn('tray-arrow-up', 'BON DE SORTIE', c_bs[0], c_bs[1], lambda x: self.open_mode('stock_out')))
                grid.add_widget(self._create_dash_btn('tray-arrow-down', "BON D'ENTRÉE", c_be[0], c_be[1], lambda x: self.open_mode('stock_in')))
                grid.add_widget(self._create_dash_btn('keyboard-return', 'RETOUR CLIENT', c_rc[0], c_rc[1], lambda x: self.open_mode('return_sale')))
                grid.add_widget(self._create_dash_btn('undo', 'RETOUR FOURNISSEUR', c_rf[0], c_rf[1], lambda x: self.open_mode('return_purchase')))
                grid.add_widget(self._create_dash_btn('transfer', 'TRANSFERT DE STOCK', c_tr[0], c_tr[1], lambda x: self.open_mode('transfer')))
                grid.add_widget(self._create_dash_btn('database-edit', 'PRODUITS', c_pr[0], c_pr[1], lambda x: self.open_mode('manage_products')))
                grid.add_widget(self._create_dash_btn('account-group', 'CLIENTS', c_cl[0], c_cl[1], lambda x: self.open_entity_manager('account')))
                grid.add_widget(self._create_dash_btn('truck-delivery', 'FOURNISSEURS', c_fo[0], c_fo[1], lambda x: self.open_entity_manager('supplier')))
                ops_card.add_widget(grid)

                grid_bottom = MDGridLayout(cols=2, spacing=dp(10), adaptive_height=True)
                grid_bottom.add_widget(self._create_dash_btn('cash-minus', 'DÉPENSES & CHARGES', c_de[0], c_de[1], lambda x: self.open_add_expense_dialog()))
                grid_bottom.add_widget(self._create_dash_btn('book-open-page-variant', 'CATALOGUE', c_ca[0], c_ca[1], self.open_catalogue_browser))
                ops_card.add_widget(grid_bottom)

            self.buttons_container.add_widget(ops_card)

            if has_multiple_stores and not self.is_seller_mode:
                multi_blue = (0.05, 0.32, 0.76, 1)
                multi_card = MDCard(
                    orientation='vertical',
                    padding=[dp(14), dp(14)],
                    spacing=dp(11),
                    radius=[20],
                    md_bg_color=(0.89, 0.93, 0.99, 1),
                    line_color=(0.66, 0.78, 0.95, 1),
                    line_width=1.2,
                    elevation=2,
                    size_hint_y=None,
                    adaptive_height=True,
                )

                header_multi = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(50), spacing=dp(10))

                title_col = MDBoxLayout(
                    orientation='vertical',
                    size_hint_x=1,
                    size_hint_y=None,
                    height=dp(50),
                    spacing=dp(3),
                    pos_hint={'center_y': 0.5},
                )
                lbl_multi_title = MDLabel(
                    text='MULTI-MAGASINS',
                    font_name='RobotoBold',
                    font_size='14.5sp',
                    theme_text_color='Custom',
                    text_color=(0.06, 0.16, 0.36, 1),
                    halign='center',
                    valign='middle',
                    max_lines=1,
                    shorten=False,
                    shorten_from='right',
                    size_hint=(1, None),
                    height=dp(22),
                )

                status_pill_btn = MDCard(
                    orientation='horizontal',
                    size_hint=(1, None),
                    height=dp(25),
                    radius=[9],
                    elevation=0,
                    md_bg_color=(0.95, 0.98, 1, 1),
                    line_color=(0.45, 0.66, 0.94, 1),
                    line_width=1,
                    padding=[dp(8), 0],
                    spacing=dp(5),
                    ripple_behavior=True,
                    on_release=self.open_multi_stores_status_dialog,
                )
                status_pill_ico = MDIcon(
                    icon='server-network',
                    theme_text_color='Custom',
                    text_color=multi_blue,
                    font_size='13.5sp',
                    size_hint=(None, None),
                    size=(dp(14), dp(14)),
                    pos_hint={'center_y': 0.5},
                )
                lbl_multi_sub = MDLabel(
                    text=f'Vérifier réseau ({len(valid_stores)} mag.)',
                    font_name='RobotoBold',
                    font_size='10.5sp',
                    theme_text_color='Custom',
                    text_color=multi_blue,
                    max_lines=1,
                    shorten=False,
                    shorten_from='right',
                    halign='center',
                    valign='middle',
                    size_hint=(None, None),
                    height=dp(25),
                    pos_hint={'center_y': 0.5},
                )
                status_pill_btn.add_widget(MDBoxLayout())
                status_pill_btn.add_widget(status_pill_ico)
                status_pill_btn.add_widget(lbl_multi_sub)
                status_pill_btn.add_widget(MDBoxLayout())

                def _fit_multi_header(*_):
                    if title_col.width > 0:
                        mw = max(dp(20), title_col.width - dp(2))
                        sp = 14.5
                        lbl_multi_title.shorten = False
                        lbl_multi_title.text_size = (None, None)
                        lbl_multi_title.font_size = f'{sp}sp'
                        lbl_multi_title.texture_update()
                        while lbl_multi_title.texture_size[0] > mw and sp > 10.0:
                            sp = max(10.0, sp - 0.5)
                            lbl_multi_title.font_size = f'{sp}sp'
                            lbl_multi_title.texture_update()
                        lbl_multi_title.text_size = (mw, dp(22))
                        if lbl_multi_title.texture_size[0] > mw:
                            lbl_multi_title.shorten = True

                    if status_pill_btn.width > 0:
                        pill_mw = max(dp(20), status_pill_btn.width - dp(36))
                        psp = 10.5
                        lbl_multi_sub.shorten = False
                        lbl_multi_sub.text_size = (None, None)
                        lbl_multi_sub.font_size = f'{psp}sp'
                        lbl_multi_sub.texture_update()
                        while lbl_multi_sub.texture_size[0] > pill_mw and psp > 8.0:
                            psp = max(8.0, psp - 0.5)
                            lbl_multi_sub.font_size = f'{psp}sp'
                            lbl_multi_sub.texture_update()
                        nat_w = lbl_multi_sub.texture_size[0]
                        if nat_w > pill_mw:
                            lbl_multi_sub.width = pill_mw
                            lbl_multi_sub.text_size = (pill_mw, dp(25))
                            lbl_multi_sub.shorten = True
                        else:
                            lbl_multi_sub.width = nat_w
                            lbl_multi_sub.text_size = (None, None)
                            lbl_multi_sub.shorten = False

                title_col.bind(width=_fit_multi_header)
                status_pill_btn.bind(width=_fit_multi_header)
                Clock.schedule_once(_fit_multi_header, 0)

                title_col.add_widget(lbl_multi_title)
                title_col.add_widget(status_pill_btn)
                header_multi.add_widget(title_col)

                btn_m_hist = self._ui_card_btn(
                    'SUIVI MIROIR',
                    (0.35, 0.20, 0.72, 1),
                    text_color=(1, 1, 1, 1),
                    icon='swap-horizontal-bold',
                    height=50,
                    radius=13,
                    font_size='11.5sp',
                    border_color=(0.28, 0.14, 0.62, 1),
                    elevation=1,
                    on_release=lambda x: self.open_remote_transfer_selector('remote_history'),
                )
                btn_m_hist.size_hint_x = None
                btn_m_hist.width = dp(126)
                btn_m_hist.padding = [dp(10), 0]
                btn_m_hist.spacing = dp(5)
                if getattr(btn_m_hist, '_ico', None):
                    btn_m_hist._ico.font_size = '18sp'
                    btn_m_hist._ico.size = (dp(19), dp(19))
                header_multi.add_widget(btn_m_hist)
                multi_card.add_widget(header_multi)
                multi_card.add_widget(MDSeparator(height=dp(1), color=(0.76, 0.84, 0.95, 1)))

                def _modern_action(icon, text, color_icon, color_bg, action):
                    c = MDCard(
                        orientation='vertical',
                        padding=[dp(4), dp(9), dp(4), dp(7)],
                        spacing=dp(5),
                        radius=[14],
                        ripple_behavior=True,
                        on_release=action,
                        md_bg_color=color_bg,
                        line_color=(color_icon[0], color_icon[1], color_icon[2], 0.26),
                        line_width=1,
                        elevation=0,
                        size_hint_y=None,
                        height=dp(78),
                    )
                    badge = self._ui_icon_pill(
                        icon,
                        (1, 1, 1, 0.92),
                        color_icon,
                        size_dp=34,
                        radius=17,
                        icon_size='19sp',
                    )
                    badge.pos_hint = {'center_x': 0.5}
                    c.add_widget(badge)
                    lbl_act = MDLabel(
                        text=text,
                        halign='center',
                        valign='middle',
                        font_name='RobotoBold',
                        font_size='11.5sp',
                        theme_text_color='Custom',
                        text_color=(0.12, 0.16, 0.24, 1),
                        max_lines=1,
                        shorten=False,
                        shorten_from='right',
                    )

                    def _fit_mod_lbl(*_):
                        if c.width <= 0:
                            return
                        mw = max(dp(16), c.width - dp(8))
                        sp = 11.5
                        lbl_act.shorten = False
                        lbl_act.text_size = (None, None)
                        lbl_act.font_size = f'{sp}sp'
                        lbl_act.texture_update()
                        while lbl_act.texture_size[0] > mw and sp > 8.5:
                            sp = max(8.5, sp - 0.5)
                            lbl_act.font_size = f'{sp}sp'
                            lbl_act.texture_update()
                        lbl_act.text_size = (mw, None)
                        if lbl_act.texture_size[0] > mw:
                            lbl_act.shorten = True

                    c.bind(width=_fit_mod_lbl)
                    Clock.schedule_once(_fit_mod_lbl, 0)
                    c.add_widget(lbl_act)
                    return c

                row_tr = MDBoxLayout(orientation='horizontal', spacing=dp(8), adaptive_height=True)
                row_tr.add_widget(_modern_action('package-up', 'ENVOYER STOCK', (0.07, 0.40, 0.82, 1), (0.97, 0.99, 1, 1), lambda x: self.open_remote_transfer_selector('remote_transfer_out')))
                row_tr.add_widget(_modern_action('package-down', 'RECEVOIR STOCK', (0.04, 0.58, 0.25, 1), (0.94, 0.99, 0.95, 1), lambda x: self.open_remote_transfer_selector('remote_transfer_in')))
                multi_card.add_widget(row_tr)

                row_ret = MDBoxLayout(orientation='horizontal', spacing=dp(8), adaptive_height=True)
                row_ret.add_widget(_modern_action('arrow-u-left-top', 'RETOUR ENTRANT', (0.82, 0.12, 0.14, 1), (1, 0.94, 0.94, 1), lambda x: self.open_remote_transfer_selector('remote_return_client')))
                row_ret.add_widget(_modern_action('arrow-u-right-top', 'RETOUR SORTANT', (0.52, 0.14, 0.68, 1), (0.96, 0.93, 1, 1), lambda x: self.open_remote_transfer_selector('remote_return_supplier')))
                multi_card.add_widget(row_ret)

                multi_card.add_widget(
                    self._ui_card_btn(
                        'STOCK DES MAGASINS',
                        multi_blue,
                        icon='eye-outline',
                        height=46,
                        radius=12,
                        font_size='13sp',
                        elevation=1,
                        on_release=lambda x: self.open_remote_transfer_selector('remote_stock_view'),
                    )
                )
                multi_card.add_widget(
                    self._ui_card_btn(
                        'UNIFIER PRODUITS & CODES',
                        (0.10, 0.17, 0.30, 1),
                        icon='cloud-sync',
                        height=46,
                        radius=12,
                        font_size='13sp',
                        elevation=1,
                        on_release=self.open_sync_articles_dialog,
                    )
                )
                self.buttons_container.add_widget(multi_card)

            self.stats_card_container.clear_widgets()
            self.stats_card_container.md_bg_color = (0.95, 0.94, 0.99, 1)
            self.stats_card_container.elevation = 2
            self.stats_card_container.line_color = (0.80, 0.78, 0.93, 1)
            self.stats_card_container.line_width = 1.2
            self.stats_card_container.radius = [20]
            self.stats_card_container.size_hint_y = None
            self.stats_card_container.adaptive_height = True
            self.stats_card_container.padding = dp(14)
            self.stats_card_container.spacing = dp(11)

            header_box = MDBoxLayout(orientation='vertical', size_hint_y=None, adaptive_height=True, spacing=dp(10))
            title_row = MDBoxLayout(orientation='horizontal', size_hint_y=None, adaptive_height=True, spacing=dp(8))
            title_row.add_widget(
                self._ui_icon_pill(
                    'chart-areaspline',
                    (0.36, 0.24, 0.76, 1),
                    (1, 1, 1, 1),
                    size_dp=34,
                    radius=11,
                    icon_size='19sp',
                )
            )
            self.lbl_dashboard_date = self._ui_wrap_label(
                "Tableau de Bord (Aujourd'hui)",
                font_style='Subtitle1',
                halign='left',
                bold=True,
                theme_color='Custom',
                text_color=(0.14, 0.12, 0.30, 1),
                min_h=24,
            )
            self.lbl_dashboard_date.font_size = '16sp'
            self.lbl_dashboard_date.pos_hint = {'center_y': 0.5}
            title_row.add_widget(self.lbl_dashboard_date)
            header_box.add_widget(title_row)

            if not self.is_seller_mode:
                tabs_container, self.dash_period_btns = self._ui_period_tabs(
                    on_filter=self.filter_admin_stats,
                    on_calendar=self.open_admin_stats_date_picker,
                    include_all_time=True,
                )
                tabs_container.md_bg_color = (1, 1, 1, 0.92)
                tabs_container.line_color = (0.82, 0.80, 0.93, 1)
                header_box.add_widget(tabs_container)
            else:
                self.dash_period_btns = None
            self.stats_card_container.add_widget(header_box)

            def _make_pdf_pill(box_dp: float = 30, icon_sp: str = '19sp', radius_dp: float = 9):
                pill = MDCard(
                    size_hint=(None, None),
                    size=(dp(box_dp), dp(box_dp)),
                    radius=[dp(radius_dp)],
                    elevation=1,
                    md_bg_color=(1, 0.94, 0.94, 1),
                    line_color=(0.90, 0.66, 0.66, 1),
                    line_width=1,
                    pos_hint={'center_y': 0.5},
                )
                fl = MDFloatLayout()
                fl.add_widget(
                    MDIcon(
                        icon='file-pdf-box',
                        theme_text_color='Custom',
                        text_color=(0.82, 0.14, 0.14, 1),
                        font_size=icon_sp,
                        size_hint=(None, None),
                        size=(dp(box_dp * 0.72), dp(box_dp * 0.72)),
                        halign='center',
                        valign='middle',
                        pos_hint={'center_x': 0.5, 'center_y': 0.5},
                    )
                )
                pill.add_widget(fl)
                return pill

            is_admin = not self.is_seller_mode
            hero_caisse = MDCard(
                orientation='vertical',
                padding=[dp(12), dp(9)],
                spacing=dp(4),
                radius=[16],
                md_bg_color=(0.88, 0.98, 0.91, 1),
                line_color=(0.04, 0.58, 0.22, 0.36),
                line_width=1.2,
                elevation=0,
                size_hint_y=None,
                adaptive_height=True,
                ripple_behavior=is_admin,
            )
            if is_admin:
                hero_caisse.bind(on_release=lambda x: self.download_report_mobile('net_caisse'))

            hero_top = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(32), spacing=dp(8))
            hero_top.add_widget(self._ui_icon_pill('cash-multiple', (1, 1, 1, 0.96), (0.04, 0.58, 0.22, 1), size_dp=30, radius=15, icon_size='18sp'))
            hero_top.add_widget(
                MDLabel(
                    text='TOTAL EN CAISSE',
                    font_size='13.5sp',
                    bold=True,
                    theme_text_color='Custom',
                    text_color=(0.04, 0.44, 0.17, 1),
                    valign='middle',
                    pos_hint={'center_y': 0.5},
                )
            )
            if is_admin:
                hero_top.add_widget(_make_pdf_pill(box_dp=32, icon_sp='20sp', radius_dp=9))
            hero_caisse.add_widget(hero_top)

            self.lbl_caisse = MDLabel(
                text='0,00 DA',
                font_style='H5',
                font_size='24sp',
                bold=True,
                halign='center',
                valign='middle',
                theme_text_color='Custom',
                text_color=(0.03, 0.50, 0.18, 1),
                size_hint_y=None,
                height=dp(32),
                max_lines=1,
            )
            hero_caisse.add_widget(self.lbl_caisse)

            hero_sub_pill = MDCard(
                orientation='horizontal',
                size_hint=(1, None),
                height=dp(22),
                radius=[7],
                elevation=0,
                md_bg_color=(1, 1, 1, 0.68),
                line_color=(0.04, 0.58, 0.22, 0.16),
                line_width=1,
                padding=[dp(8), 0],
            )
            hero_sub = MDLabel(
                text='Ventes payées + Versements - Dépenses',
                font_size='11sp',
                bold=True,
                halign='center',
                valign='middle',
                theme_text_color='Custom',
                text_color=(0.14, 0.38, 0.22, 1),
                max_lines=1,
                shorten=False,
            )

            def _fit_hero_sub(*_):
                if hero_sub_pill.width <= 0:
                    return
                mw = max(dp(40), hero_sub_pill.width - dp(16))
                sp = 11.0
                hero_sub.shorten = False
                hero_sub.text_size = (None, None)
                hero_sub.font_size = f'{sp}sp'
                hero_sub.texture_update()
                while hero_sub.texture_size[0] > mw and sp > 8.5:
                    sp = max(8.5, sp - 0.5)
                    hero_sub.font_size = f'{sp}sp'
                    hero_sub.texture_update()
                hero_sub.text_size = (mw, None)
                if hero_sub.texture_size[0] > mw:
                    hero_sub.shorten = True

            hero_sub_pill.bind(width=_fit_hero_sub)
            Clock.schedule_once(_fit_hero_sub, 0)
            hero_sub_pill.add_widget(hero_sub)
            hero_caisse.add_widget(hero_sub_pill)
            self.stats_card_container.add_widget(hero_caisse)

            if is_admin:
                stats_grid = MDGridLayout(cols=2, spacing=dp(10), adaptive_height=True)

                def _stat_card(icon, title, attr_name, color_bg, color_icon, on_tap=None, has_pdf: bool = False):
                    c = MDCard(
                        orientation='vertical',
                        padding=[dp(10), dp(9)],
                        spacing=dp(6),
                        radius=[15],
                        md_bg_color=color_bg,
                        line_color=(color_icon[0], color_icon[1], color_icon[2], 0.26),
                        line_width=1,
                        elevation=0,
                        size_hint_y=None,
                        height=dp(96),
                        ripple_behavior=bool(on_tap),
                    )
                    if on_tap:
                        c.bind(on_release=on_tap)
                    top = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(32), spacing=dp(6))
                    top.add_widget(self._ui_icon_pill(icon, (1, 1, 1, 0.94), color_icon, size_dp=26, radius=13, icon_size='15sp'))
                    lbl_t = self._ui_wrap_label(
                        title,
                        font_style='Caption',
                        halign='left',
                        bold=True,
                        theme_color='Custom',
                        text_color=(0.22, 0.25, 0.32, 1),
                        min_h=16,
                    )
                    lbl_t.font_size = '11.5sp'
                    lbl_t.max_lines = 2
                    lbl_t.pos_hint = {'center_y': 0.5}
                    top.add_widget(lbl_t)
                    if has_pdf:
                        top.add_widget(_make_pdf_pill(box_dp=28, icon_sp='18sp', radius_dp=8))
                    val_lbl = MDLabel(
                        text='0,00 DA',
                        halign='center',
                        valign='middle',
                        font_style='Subtitle1',
                        font_size='16.5sp',
                        bold=True,
                        theme_text_color='Custom',
                        text_color=(0.1, 0.12, 0.16, 1),
                        max_lines=1,
                    )
                    setattr(self, attr_name, val_lbl)
                    c.add_widget(top)
                    c.add_widget(val_lbl)
                    return c

                stats_grid.add_widget(_stat_card('check-decagram', 'Ventes Payées', 'lbl_ventes_payees', (0.93, 0.97, 1.0, 1), (0.09, 0.44, 0.84, 1), on_tap=lambda x: self.download_report_mobile('ventes_payees'), has_pdf=True))
                stats_grid.add_widget(_stat_card('clock-outline', 'Dettes Ventes', 'lbl_dettes_ventes', (1.0, 0.94, 0.94, 1), (0.82, 0.12, 0.12, 1), on_tap=lambda x: self.download_report_mobile('dettes_ventes'), has_pdf=True))
                stats_grid.add_widget(_stat_card('chart-line-variant', 'Bénéfice Net', 'lbl_total_profit', (0.92, 0.99, 0.96, 1), (0.04, 0.56, 0.35, 1)))
                stats_grid.add_widget(_stat_card('cash-remove', 'Dépenses', 'lbl_total_depenses', (1.0, 0.96, 0.90, 1), (0.88, 0.42, 0, 1)))
                stats_grid.add_widget(_stat_card('account-cash', 'Créances Clients', 'lbl_total_creance', (0.97, 0.94, 1.0, 1), (0.52, 0.12, 0.68, 1)))
                stats_grid.add_widget(_stat_card('truck-fast', 'Dettes Fournisseurs', 'lbl_total_dette', (1.0, 0.93, 0.94, 1), (0.8, 0.12, 0.16, 1)))
                self.stats_card_container.add_widget(stats_grid)

            self.check_and_load_stats()
            if is_admin:
                self.filter_admin_stats('auj')
        finally:
            self._updating_dashboard_ui = False

    def open_multi_stores_status_dialog(self, instance=None):
        import concurrent.futures

        if getattr(self, 'multi_status_dialog', None):
            try:
                self.multi_status_dialog.dismiss()
            except Exception:
                pass
            self.multi_status_dialog = None

        cfg = self.store.get('servers_config') if self.store and self.store.exists('servers_config') else {}
        servers_raw = cfg.get('list', [])
        active_idx = cfg.get('active_index', 0)
        valid_entries = [
            (idx, srv)
            for idx, srv in enumerate(servers_raw if isinstance(servers_raw, list) else [])
            if isinstance(srv, dict)
            and (
                str(srv.get('local_ip', '')).strip()
                or str(srv.get('ext_ip', '')).strip()
                or str(srv.get('name', '')).strip()
            )
        ]
        valid_entries.sort(key=lambda item: (0 if item[0] == active_idx else 1, str(item[1].get('name', '')).lower()))

        self._multi_status_gen = getattr(self, '_multi_status_gen', 0) + 1
        status_refs = {}

        content = MDBoxLayout(
            orientation='vertical',
            spacing=dp(8),
            size_hint_y=None,
            height=min(dp(640), Window.height * 0.86),
            padding=[0, dp(2), 0, 0],
        )

        top_hdr = MDBoxLayout(orientation='horizontal', size_hint=(1, None), height=dp(36), spacing=dp(8))
        top_hdr.add_widget(MDLabel(text='État des Magasins', font_style='H6', bold=True, theme_text_color='Primary', valign='center'))
        btn_ref = self._ui_icon_pill(
            'refresh',
            (0.90, 0.95, 1, 1),
            (0.09, 0.44, 0.84, 1),
            size_dp=34,
            radius=10,
            icon_size='19sp',
        )
        top_hdr.add_widget(btn_ref)
        content.add_widget(top_hdr)

        kpi_row = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint=(1, None), height=dp(46))
        card_on = MDCard(
            orientation='horizontal',
            size_hint_x=0.5,
            radius=[11],
            elevation=0,
            md_bg_color=(0.90, 0.98, 0.92, 1),
            line_color=(0.62, 0.86, 0.68, 1),
            line_width=1,
            padding=[dp(12), 0],
            spacing=dp(6),
        )
        card_on.add_widget(MDLabel(text='CONNECTÉS :', halign='left', font_style='Caption', bold=True, theme_text_color='Custom', text_color=(0.04, 0.48, 0.18, 1), valign='middle'))
        lbl_on_cnt = MDLabel(text='0', halign='right', valign='middle', font_style='H6', bold=True, theme_text_color='Custom', text_color=(0.04, 0.58, 0.22, 1), size_hint_x=None, width=dp(34))
        card_on.add_widget(lbl_on_cnt)

        card_off = MDCard(
            orientation='horizontal',
            size_hint_x=0.5,
            radius=[11],
            elevation=0,
            md_bg_color=(1, 0.93, 0.93, 1),
            line_color=(0.94, 0.74, 0.74, 1),
            line_width=1,
            padding=[dp(12), 0],
            spacing=dp(6),
        )
        card_off.add_widget(MDLabel(text='HORS LIGNE :', halign='left', font_style='Caption', bold=True, theme_text_color='Custom', text_color=(0.74, 0.12, 0.12, 1), valign='middle'))
        lbl_off_cnt = MDLabel(text='0', halign='right', valign='middle', font_style='H6', bold=True, theme_text_color='Custom', text_color=(0.82, 0.12, 0.12, 1), size_hint_x=None, width=dp(34))
        card_off.add_widget(lbl_off_cnt)
        kpi_row.add_widget(card_on)
        kpi_row.add_widget(card_off)
        content.add_widget(kpi_row)

        scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
        list_layout = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(6), padding=[dp(2), dp(2), dp(2), dp(4)])

        for orig_idx, srv in valid_entries:
            is_active = orig_idx == active_idx
            card = MDCard(
                orientation='horizontal',
                size_hint_y=None,
                height=dp(52),
                padding=[dp(10), 0, dp(10), 0],
                spacing=dp(9),
                radius=[12],
                elevation=0,
                md_bg_color=(0.92, 0.96, 1, 1) if is_active else (0.985, 0.99, 1, 1),
                line_color=(0.09, 0.44, 0.84, 0.55) if is_active else (0.87, 0.89, 0.94, 1),
                line_width=1.3 if is_active else 1,
            )
            pill = self._ui_icon_pill('wifi-sync', (0.93, 0.94, 0.97, 1), (0.45, 0.48, 0.55, 1), size_dp=34, radius=10, icon_size='19sp')
            card.add_widget(pill)

            name_box = MDBoxLayout(orientation='horizontal', size_hint_x=1, spacing=dp(6))
            lbl_store = MDLabel(
                text=self.fix_text(srv.get('name', f'Magasin {orig_idx + 1}')),
                bold=True,
                font_style='Subtitle2',
                font_size='14sp',
                theme_text_color='Primary',
                font_name='ArabicFont',
                max_lines=1,
                shorten=True,
                shorten_from='right',
                valign='middle',
                pos_hint={'center_y': 0.5},
            )
            if is_active:
                lbl_store.size_hint_x = None
                lbl_store.text_size = (None, None)
                lbl_store.texture_update()
                lbl_store.width = min(dp(110), lbl_store.texture_size[0] + dp(2))
                lbl_store.text_size = (lbl_store.width, dp(22))
                name_box.add_widget(lbl_store)

                act_badge = MDCard(
                    size_hint=(None, None),
                    size=(dp(48), dp(20)),
                    radius=[7],
                    elevation=0,
                    md_bg_color=(0.09, 0.44, 0.84, 1),
                    pos_hint={'center_y': 0.5},
                )
                act_fl = MDFloatLayout()
                act_fl.add_widget(
                    MDLabel(
                        text='ACTIF',
                        font_name='RobotoBold',
                        font_size='9.5sp',
                        halign='center',
                        valign='middle',
                        max_lines=1,
                        shorten=False,
                        size_hint=(None, None),
                        size=(dp(48), dp(20)),
                        text_size=(dp(48), dp(20)),
                        pos_hint={'center_x': 0.5, 'center_y': 0.5},
                        theme_text_color='Custom',
                        text_color=(1, 1, 1, 1),
                    )
                )
                act_badge.add_widget(act_fl)
                name_box.add_widget(act_badge)
                name_box.add_widget(MDBoxLayout())
            else:
                lbl_store.size_hint_x = 1
                name_box.add_widget(lbl_store)

            card.add_widget(name_box)

            lbl_st = MDLabel(
                text='Vérif...',
                font_style='Caption',
                font_size='11.5sp',
                bold=True,
                theme_text_color='Hint',
                halign='right',
                valign='middle',
                size_hint_x=None,
                width=dp(96),
                max_lines=1,
                shorten=True,
                pos_hint={'center_y': 0.5},
            )
            card.add_widget(lbl_st)

            dot = MDIcon(icon='circle', theme_text_color='Custom', text_color=(0.65, 0.68, 0.74, 1), font_size='12sp', size_hint=(None, None), size=(dp(14), dp(14)), pos_hint={'center_y': 0.5})
            card.add_widget(dot)

            status_refs[orig_idx] = {'card': card, 'pill': pill, 'lbl': lbl_st, 'dot': dot, 'is_active': is_active, 'state': None}
            list_layout.add_widget(card)

        scroll.add_widget(list_layout)
        content.add_widget(scroll)
        content.add_widget(
            self._ui_card_btn(
                'FERMER',
                (0.92, 0.93, 0.95, 1),
                text_color=(0.35, 0.35, 0.4, 1),
                height=42,
                on_release=lambda x: self.multi_status_dialog.dismiss() if getattr(self, 'multi_status_dialog', None) else None,
            )
        )

        self.multi_status_dialog = MDDialog(
            title='',
            type='custom',
            content_cls=content,
            size_hint=(0.95, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.multi_status_dialog, top_pad=14, side_pad=12, bottom_pad=12, spacer_top=0)
        self.multi_status_dialog.open()

        def _update_counters():
            on_c = sum(1 for v in status_refs.values() if v['state'] is True)
            off_c = sum(1 for v in status_refs.values() if v['state'] is False)
            lbl_on_cnt.text = str(on_c)
            lbl_off_cnt.text = str(off_c)

        def _run_probe(x=None):
            self._multi_status_gen = getattr(self, '_multi_status_gen', 0) + 1
            cur_gen = self._multi_status_gen
            btn_ref.disabled = True
            lbl_on_cnt.text = '...'
            lbl_off_cnt.text = '...'
            for ref in status_refs.values():
                ref['state'] = None
                ref['pill']._ico.icon = 'wifi-sync'
                ref['pill']._ico.text_color = (0.45, 0.48, 0.55, 1)
                if getattr(ref['pill'], '_bg_color_instr', None):
                    ref['pill']._bg_color_instr.rgba = (0.93, 0.94, 0.97, 1)
                ref['lbl'].text = 'Vérif...'
                ref['lbl'].theme_text_color = 'Hint'
                ref['dot'].text_color = (0.65, 0.68, 0.74, 1)

            def _probe_one(entry):
                o_idx, s_data = entry
                if cur_gen != getattr(self, '_multi_status_gen', 0):
                    return
                loc_ip = str(s_data.get('local_ip', '') or '').strip()
                ext_ip = str(s_data.get('ext_ip', '') or '').strip()
                hdrs = ApiClient.build_headers(pin=s_data.get('pin', ''), extra={'Connection': 'close'})
                loc_urls = [(u, 'Local', 0) for u in ApiClient.candidate_urls(loc_ip, '', '/api/ping')]
                ext_urls = [(u, 'Externe', 1) for u in ApiClient.candidate_urls('', ext_ip, '/api/ping')]
                all_targets = loc_urls + ext_urls

                def _try_url(item):
                    u, mode_lbl, prio = item
                    try:
                        t0 = time.perf_counter()
                        r = requests.get(u, headers=hdrs, timeout=1.5, verify=False)
                        if r.status_code == 200:
                            ms = max(1, int((time.perf_counter() - t0) * 1000))
                            return prio, ms, mode_lbl
                    except Exception:
                        pass
                    return None

                online = False
                net_mode = ''
                ms_val = 0
                if all_targets:
                    with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(all_targets), 4)) as sub_pool:
                        hits = [res for res in sub_pool.map(_try_url, all_targets) if res is not None]
                    if hits:
                        hits.sort(key=lambda h: (h[0], h[1]))
                        _, ms_val, net_mode = hits[0]
                        online = True

                def _apply_one(dt):
                    if cur_gen != getattr(self, '_multi_status_gen', 0):
                        return
                    if not getattr(self, 'multi_status_dialog', None) or not self.multi_status_dialog.parent:
                        return
                    ref = status_refs.get(o_idx)
                    if not ref:
                        return
                    ref['state'] = online
                    if online:
                        ref['pill']._ico.icon = 'wifi'
                        ref['pill']._ico.text_color = (0.04, 0.62, 0.25, 1)
                        if getattr(ref['pill'], '_bg_color_instr', None):
                            ref['pill']._bg_color_instr.rgba = (0.89, 0.98, 0.91, 1)
                        ref['lbl'].text = f'{net_mode} • {ms_val}ms'
                        ref['lbl'].theme_text_color = 'Custom'
                        ref['lbl'].text_color = (0.04, 0.58, 0.22, 1)
                        ref['dot'].text_color = (0.04, 0.72, 0.26, 1)
                    else:
                        ref['pill']._ico.icon = 'wifi-off'
                        ref['pill']._ico.text_color = (0.82, 0.14, 0.14, 1)
                        if getattr(ref['pill'], '_bg_color_instr', None):
                            ref['pill']._bg_color_instr.rgba = (1, 0.92, 0.92, 1)
                        ref['lbl'].text = 'Hors ligne'
                        ref['lbl'].theme_text_color = 'Custom'
                        ref['lbl'].text_color = (0.82, 0.14, 0.14, 1)
                        ref['dot'].text_color = (0.85, 0.15, 0.15, 1)
                    _update_counters()

                Clock.schedule_once(_apply_one, 0)

            def _worker():
                try:
                    if valid_entries:
                        with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(valid_entries), 6)) as pool:
                            list(pool.map(_probe_one, valid_entries))
                finally:
                    def _done(dt):
                        if cur_gen == getattr(self, '_multi_status_gen', 0):
                            btn_ref.disabled = False
                            _update_counters()

                    Clock.schedule_once(_done, 0)

            threading.Thread(target=_worker, daemon=True).start()

        btn_ref.bind(on_release=_run_probe)
        _run_probe()

    def check_and_load_stats(self):
        if self.is_server_reachable:
            self.fetch_dashboard_stats()
            if not self.is_seller_mode:
                self.fetch_admin_stats()

    def open_admin_stats_date_picker(self, instance):
        date_dialog = MDDatePicker(mode='range')
        date_dialog.bind(on_save=self._on_admin_stats_date_save)
        date_dialog.open()

    def _on_admin_stats_date_save(self, instance, value, date_range):
        if date_range:
            self.filter_admin_stats('custom', date_range[0], date_range[-1])
        else:
            self.filter_admin_stats('custom', value, value)

    def filter_admin_stats(self, filter_type=None, specific_start=None, specific_end=None):
        if self.is_seller_mode:
            return
        today = datetime.now().date()
        start_d, end_d = today, today
        cal_lbl = 'CAL'
        active_k = filter_type or 'auj'

        if filter_type == 'custom' and specific_start:
            start_d, end_d = specific_start, (specific_end or specific_start)
            cal_lbl = start_d.strftime('%d/%m') if start_d == end_d else 'CAL'
            if getattr(self, 'lbl_dashboard_date', None):
                self.lbl_dashboard_date.text = (
                    f"Tableau de Bord ({start_d.strftime('%d/%m')} - {end_d.strftime('%d/%m')})"
                    if start_d != end_d
                    else f"Tableau de Bord ({start_d.strftime('%d/%m/%Y')})"
                )
        elif filter_type == 'hier':
            start_d = end_d = today - timedelta(days=1)
            if getattr(self, 'lbl_dashboard_date', None):
                self.lbl_dashboard_date.text = 'Tableau de Bord (Hier)'
        elif filter_type == 'semaine':
            start_d = today - timedelta(days=(today.weekday() + 2) % 7)
            if getattr(self, 'lbl_dashboard_date', None):
                self.lbl_dashboard_date.text = 'Tableau de Bord (Cette semaine)'
        elif filter_type == 'mois':
            start_d = today.replace(day=1)
            if getattr(self, 'lbl_dashboard_date', None):
                self.lbl_dashboard_date.text = 'Tableau de Bord (Ce mois)'
        elif filter_type == 'tout':
            start_d = datetime.strptime('2000-01-01', '%Y-%m-%d').date()
            if getattr(self, 'lbl_dashboard_date', None):
                self.lbl_dashboard_date.text = 'Tableau de Bord (Tout le temps)'
        else:
            active_k = 'auj'
            if getattr(self, 'lbl_dashboard_date', None):
                self.lbl_dashboard_date.text = "Tableau de Bord (Aujourd'hui)"

        if getattr(self, 'dash_period_btns', None):
            self._activate_period_tab(self.dash_period_btns, active_k, cal_lbl)

        self.admin_start_date = str(start_d)
        self.admin_end_date = str(end_d)
        self.fetch_admin_stats()
        self.fetch_dashboard_stats()

    def fetch_dashboard_stats(self):
        if not self.is_server_reachable:
            return
        today_str = datetime.now().strftime('%Y-%m-%d')
        s_date = getattr(self, 'admin_start_date', None) or today_str
        e_date = getattr(self, 'admin_end_date', None) or today_str
        body = json.dumps({
            'username': self.current_user_name,
            'is_seller': self.is_seller_mode,
            'start_date': s_date,
            'end_date': e_date,
        })
        UrlRequest(f'{self.api_base}/api/daily_stats', req_body=body, method='POST', on_success=self._apply_server_stats)

    @mainthread
    def _apply_server_stats(self, req, result):
        if not isinstance(result, dict):
            return
        if self.is_seller_mode:
            c_pay = FinancialEngine.to_decimal(result.get('c_pay', 0))
            if getattr(self, 'lbl_caisse', None):
                self.lbl_caisse.text = FinancialEngine.format_money(c_pay)

    def fetch_admin_stats(self):
        if not self.is_server_reachable or self.is_seller_mode:
            return
        today_str = datetime.now().strftime('%Y-%m-%d')
        s_date = getattr(self, 'admin_start_date', None) or today_str
        e_date = getattr(self, 'admin_end_date', None) or today_str
        UrlRequest(f'{self.api_base}/api/admin_stats?start_date={s_date}&end_date={e_date}', method='GET', on_success=self._apply_admin_stats)

    @mainthread
    def _apply_admin_stats(self, req, result):
        if not isinstance(result, dict) or result.get('status') != 'success':
            return
        data = result.get('data', {})
        caisse = FinancialEngine.to_decimal(data.get('total_caisse', 0))
        v_payees = FinancialEngine.to_decimal(data.get('ventes_payees', 0))
        d_ventes = FinancialEngine.to_decimal(data.get('dettes_ventes', 0))
        profit = FinancialEngine.to_decimal(data.get('profit_total', 0))
        depenses = FinancialEngine.to_decimal(data.get('depenses', 0))
        cust_debts = FinancialEngine.to_decimal(data.get('customer_debts', 0))
        supp_debts = FinancialEngine.to_decimal(data.get('supplier_debts', 0))

        self._latest_admin_stats = {
            'total_caisse': f'{caisse:.2f}',
            'ventes_payees': f'{v_payees:.2f}',
            'dettes_ventes': f'{d_ventes:.2f}',
            'profit_total': f'{profit:.2f}',
            'depenses': f'{depenses:.2f}',
            'customer_debts': f'{cust_debts:.2f}',
            'supplier_debts': f'{supp_debts:.2f}',
        }

        if getattr(self, 'lbl_caisse', None):
            self.lbl_caisse.text = FinancialEngine.format_money(caisse)
        if getattr(self, 'lbl_ventes_payees', None):
            self.lbl_ventes_payees.text = FinancialEngine.format_money(v_payees)
        if getattr(self, 'lbl_dettes_ventes', None):
            self.lbl_dettes_ventes.text = FinancialEngine.format_money(d_ventes)
        if getattr(self, 'lbl_total_profit', None):
            sign = '+ ' if profit > 0 else '- ' if profit < 0 else ''
            self.lbl_total_profit.text = f'{sign}{FinancialEngine.format_money(abs(profit))}'
            self.lbl_total_profit.text_color = (0.04, 0.58, 0.22, 1) if profit >= 0 else (0.82, 0.12, 0.12, 1)
        if getattr(self, 'lbl_total_depenses', None):
            self.lbl_total_depenses.text = FinancialEngine.format_money(depenses)
        if getattr(self, 'lbl_total_creance', None):
            self.lbl_total_creance.text = FinancialEngine.format_money(cust_debts)
        if getattr(self, 'lbl_total_dette', None):
            self.lbl_total_dette.text = FinancialEngine.format_money(supp_debts)

    def download_report_mobile(self, report_type: str):
        now = time.time()
        if now - getattr(self, '_last_pdf_card_click_time', 0) < 0.45:
            return
        self._last_pdf_card_click_time = now

        if getattr(self, 'smart_pdf_dialog', None):
            try:
                self.smart_pdf_dialog.dismiss()
            except Exception:
                pass

        if not getattr(self, 'admin_start_date', None) or not getattr(self, 'admin_end_date', None):
            self.admin_start_date = datetime.now().strftime('%Y-%m-%d')
            self.admin_end_date = self.admin_start_date

        report_names = {
            'net_caisse': 'TOTAL EN CAISSE',
            'ventes_payees': 'Ventes Payées',
            'dettes_ventes': 'Dettes Ventes',
        }
        names_map = {
            'net_caisse': 'Caisse_Totale',
            'ventes_payees': 'Ventes_Payees',
            'dettes_ventes': 'Dettes_Ventes',
        }
        rep_name = report_names.get(report_type, 'Rapport')
        clean_name = names_map.get(report_type, 'Rapport')
        fname = f"MagPro_Vendeur_{clean_name}_{self.admin_start_date}_au_{self.admin_end_date}.pdf"

        stats_snap = dict(getattr(self, '_latest_admin_stats', None) or {})
        if not stats_snap:
            stats_snap = {
                'total_caisse': self.lbl_caisse.text if getattr(self, 'lbl_caisse', None) else '0,00 DA',
                'ventes_payees': self.lbl_ventes_payees.text if getattr(self, 'lbl_ventes_payees', None) else '0,00 DA',
                'dettes_ventes': self.lbl_dettes_ventes.text if getattr(self, 'lbl_dettes_ventes', None) else '0,00 DA',
                'profit_total': self.lbl_total_profit.text if getattr(self, 'lbl_total_profit', None) else '0,00 DA',
                'depenses': self.lbl_total_depenses.text if getattr(self, 'lbl_total_depenses', None) else '0,00 DA',
                'customer_debts': self.lbl_total_creance.text if getattr(self, 'lbl_total_creance', None) else '0,00 DA',
                'supplier_debts': self.lbl_total_dette.text if getattr(self, 'lbl_total_dette', None) else '0,00 DA',
            }

        sig_payload = {
            'api_base': self.api_base,
            'type': report_type,
            'start_date': self.admin_start_date,
            'end_date': self.admin_end_date,
            'stats': stats_snap,
        }
        doc_sig = hashlib.sha256(
            json.dumps(sig_payload, sort_keys=True, default=str).encode('utf-8')
        ).hexdigest()

        state_key = f'report_pdf_state_{report_type}'
        cached = self.store.get(state_key) if self.store and self.store.exists(state_key) else {}

        is_downloaded_fresh = (
            isinstance(cached, dict)
            and cached.get('sig') == doc_sig
            and self._check_pdf_exists(cached.get('path', ''), cached.get('uri', ''))
        )

        state_box = {
            'ready': is_downloaded_fresh,
            'path': cached.get('path', '') if is_downloaded_fresh else '',
            'uri_str': cached.get('uri', '') if is_downloaded_fresh else '',
            'fname': cached.get('fname', fname) if is_downloaded_fresh else fname,
            'busy': False,
        }

        period_txt = (
            f'Le {self.admin_start_date}'
            if self.admin_start_date == self.admin_end_date
            else f'Du {self.admin_start_date} au {self.admin_end_date}'
        )

        content = MDBoxLayout(orientation='vertical', spacing=dp(12), size_hint_y=None, adaptive_height=True, padding=[0, dp(2), 0, dp(2)])
        badge = self._ui_icon_pill(
            'file-check-outline' if is_downloaded_fresh else 'file-pdf-box',
            (0.90, 0.98, 0.92, 1) if is_downloaded_fresh else (1, 0.93, 0.93, 1),
            (0.04, 0.62, 0.25, 1) if is_downloaded_fresh else (0.82, 0.16, 0.16, 1),
            size_dp=56,
            radius=28,
            icon_size='28sp',
        )
        badge.pos_hint = {'center_x': 0.5}
        content.add_widget(badge)
        content.add_widget(MDLabel(text=f'Rapport : {rep_name}', halign='center', font_style='H6', bold=True, theme_text_color='Primary', size_hint_y=None, height=dp(28)))

        info_card = MDCard(orientation='vertical', padding=[dp(12), dp(10)], spacing=dp(6), radius=[12], elevation=0, md_bg_color=(0.95, 0.97, 1, 1), line_color=(0.84, 0.88, 0.95, 1), line_width=1, size_hint_y=None, adaptive_height=True)
        lbl_status = self._ui_wrap_label(
            f"Déjà téléchargé ({period_txt}) :\n{self.fix_text(state_box['fname'])}"
            if is_downloaded_fresh
            else f"Rapport prêt ({period_txt}) à télécharger ou partager.",
            font_style='Caption',
            halign='center',
            bold=True,
            theme_color='Secondary',
            min_h=18,
        )
        info_card.add_widget(lbl_status)
        content.add_widget(info_card)

        btn_primary = self._ui_card_btn(
            'OUVRIR' if is_downloaded_fresh else 'TÉLÉCHARGER',
            (0.09, 0.44, 0.84, 1) if is_downloaded_fresh else (0.04, 0.62, 0.25, 1),
            icon='file-eye-outline' if is_downloaded_fresh else 'download',
            size_hint_x=0.54,
            height=48,
            font_size='12.5sp',
            elevation=1,
        )
        btn_share = self._ui_card_btn(
            'PARTAGER',
            (0.0, 0.55, 0.62, 1),
            icon='share-variant',
            size_hint_x=0.46,
            height=48,
            font_size='12.5sp',
            elevation=1,
        )

        def _parse_uri(uri_str: str):
            if uri_str and platform == 'android':
                try:
                    from jnius import autoclass
                    return autoclass('android.net.Uri').parse(uri_str)
                except Exception:
                    return None
            return None

        def _mark_downloaded(f_nm: str, saved_path: str, saved_uri):
            uri_str = str(saved_uri.toString()) if saved_uri is not None else ''
            if self.store:
                self.store.put(state_key, sig=doc_sig, path=saved_path, uri=uri_str, fname=f_nm)
            state_box['ready'] = True
            state_box['path'] = saved_path
            state_box['uri_str'] = uri_str
            state_box['fname'] = f_nm

            btn_primary.md_bg_color = (0.09, 0.44, 0.84, 1)
            btn_primary._lbl.text = 'OUVRIR'
            btn_primary._ico.icon = 'file-eye-outline'
            if hasattr(badge, '_bg_color_instr') and badge._bg_color_instr:
                badge._bg_color_instr.rgba = (0.90, 0.98, 0.92, 1)
            badge._ico.icon = 'file-check-outline'
            badge._ico.text_color = (0.04, 0.62, 0.25, 1)
            lbl_status.text = f'Enregistré dans Téléchargements :\n{self.fix_text(f_nm)}'

        def _download_from_server(then_action: str | None = None):
            if not self.is_server_reachable:
                self.notify('Non connecté au serveur', 'error')
                return
            if state_box['busy'] or getattr(self, '_is_downloading_pdf', False):
                self.notify('Téléchargement déjà en cours...', 'warning')
                return
            state_box['busy'] = True
            self._is_downloading_pdf = True
            btn_primary.disabled = True
            btn_share.disabled = True
            self.notify('Génération du document...', 'info')

            url = (
                f'{self.api_base}/api/download_summary_report'
                f'?type={report_type}&start_date={self.admin_start_date}&end_date={self.admin_end_date}'
            )
            headers = ApiClient.build_headers()

            def _worker():
                err_msg = ''
                err_level = 'error'
                saved_path = ''
                saved_uri = None
                try:
                    with requests.get(
                        url,
                        headers=headers,
                        stream=True,
                        timeout=(10, 45),
                        verify=False,
                    ) as response:
                        if response.status_code == 200:
                            if 'application/json' in response.headers.get('Content-Type', ''):
                                err_msg = response.json().get('message', 'Aucune transaction trouvée.')
                                err_level = 'warning'
                            else:
                                buf = bytearray()
                                for chunk in response.iter_content(chunk_size=8192):
                                    if chunk:
                                        buf.extend(chunk)
                                raw_bytes = bytes(buf)
                                if not raw_bytes.startswith(b'%PDF'):
                                    err_msg = "Le fichier reçu n'est pas valide."
                                else:
                                    saved_path, saved_uri = self._save_bytes_to_downloads(fname, raw_bytes, 'application/pdf')
                        elif response.status_code == 404:
                            err_msg = 'Aucune donnée disponible pour cette période.'
                            err_level = 'warning'
                        else:
                            err_msg = f'Erreur serveur ({response.status_code})'
                except Exception as exc:
                    err_msg = f'Erreur : {exc}'
                finally:
                    self._is_downloading_pdf = False

                def _finish_ui(dt):
                    state_box['busy'] = False
                    btn_primary.disabled = False
                    btn_share.disabled = False
                    if err_msg:
                        self.notify(err_msg, err_level)
                        return
                    _mark_downloaded(fname, saved_path, saved_uri)
                    self.notify(f'Document enregistré : {fname}', 'success')
                    if then_action == 'share':
                        self._share_or_open_exported_file(saved_path, saved_uri, 'application/pdf', action='share')
                    elif then_action == 'view':
                        self._share_or_open_exported_file(saved_path, saved_uri, 'application/pdf', action='view')

                Clock.schedule_once(_finish_ui, 0)

            threading.Thread(target=_worker, daemon=True).start()

        def _on_primary_tap(*args):
            if state_box['busy']:
                return
            if state_box['ready'] and self._check_pdf_exists(state_box['path'], state_box['uri_str']):
                self._share_or_open_exported_file(state_box['path'], _parse_uri(state_box['uri_str']), 'application/pdf', action='view')
            else:
                _download_from_server(then_action=None)

        def _on_share_tap(*args):
            if state_box['busy']:
                return
            if state_box['ready'] and self._check_pdf_exists(state_box['path'], state_box['uri_str']):
                self._share_or_open_exported_file(state_box['path'], _parse_uri(state_box['uri_str']), 'application/pdf', action='share')
            else:
                _download_from_server(then_action='share')

        btn_primary.bind(on_release=_on_primary_tap)
        btn_share.bind(on_release=_on_share_tap)

        actions_row = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint=(1, None), height=dp(48))
        actions_row.add_widget(btn_primary)
        actions_row.add_widget(btn_share)
        content.add_widget(actions_row)
        content.add_widget(
            self._ui_card_btn(
                'FERMER',
                (0.92, 0.93, 0.95, 1),
                text_color=(0.35, 0.35, 0.4, 1),
                height=44,
                on_release=lambda x: self.smart_pdf_dialog.dismiss() if getattr(self, 'smart_pdf_dialog', None) else None,
            )
        )

        self.smart_pdf_dialog = MDDialog(
            title='',
            type='custom',
            content_cls=content,
            radius=[20, 20, 20, 20],
            size_hint=(0.94, None),
            buttons=[],
        )
        self._fit_dialog(self.smart_pdf_dialog, top_pad=16, side_pad=14, bottom_pad=14, spacer_top=0)
        self.smart_pdf_dialog.open()

    def start_auto_refresh(self):
        self.stop_auto_refresh()
        self._refresh_event = Clock.schedule_interval(self._auto_refresh_callback, 10)

    def stop_auto_refresh(self):
        if self._refresh_event:
            self._refresh_event.cancel()
            self._refresh_event = None

    def _auto_refresh_callback(self, dt):
        if self.sm.current == 'dashboard' and self.is_server_reachable:
            self.check_and_load_stats()

    def open_catalogue_browser(self, instance):
        try:
            webbrowser.open(f'{self.api_base}/menu/0')
            self.notify('Ouverture du catalogue...', 'info')
        except Exception as exc:
            self.notify(f'Erreur navigateur : {exc}', 'error')

    def open_delivery_map(self):
        if not self.is_server_reachable:
            self.notify('Serveur inaccessible (hors ligne)', 'error')
            return
        if not self.maps_enabled:
            self.notify("Cette fonctionnalité n'est pas activée sur le serveur (licence requise).", 'error')
            return
        self.notify('Sécurisation du lien...', 'info')

        pwd = ''
        if self.store and self.store.exists('credentials'):
            pwd = self.store.get('credentials').get('password', '')
        elif hasattr(self, 'password_field') and self.password_field:
            pwd = self.password_field.get_value().strip()

        def on_token(req, res):
            token = res.get('token') if isinstance(res, dict) else None
            if token:
                try:
                    webbrowser.open(f'{self.api_base}/delivery_map/{token}')
                    self.notify('Ouverture de la carte...', 'success')
                except Exception as exc:
                    self.notify(f'Erreur navigateur : {exc}', 'error')
            else:
                self.notify('Erreur : jeton non reçu du serveur.', 'error')

        def on_fail(req, err):
            _, msg = ApiClient.extract_error_message(req, err)
            self.notify(msg, 'error')

        UrlRequest(
            f'{self.api_base}/api/get_secure_map_link',
            req_body=json.dumps({'username': self.current_user_name, 'password': pwd}),
            method='POST',
            on_success=on_token,
            on_failure=on_fail,
            on_error=on_fail,
        )

    def _on_prod_header_right_tap(self, instance=None):
        if self.current_mode == 'transfer':
            self.toggle_location()
        elif self.current_mode == 'manage_products':
            self.open_filter_menu(None)
        elif self.current_mode not in ('request_stock', 'remote_transfer_out', 'remote_transfer_in', 'remote_return_client', 'remote_return_supplier'):
            self.show_entity_selection_dialog(None)

    def _build_products_screen(self):
        screen = MDScreen(name='products')
        screen.md_bg_color = (0.95, 0.96, 0.98, 1)
        root_layout = MDBoxLayout(orientation='vertical')
        header_container = MDBoxLayout(orientation='vertical', adaptive_height=True, md_bg_color=(1, 1, 1, 1))

        self.prod_toolbar = self._create_modern_header(
            'Produits',
            on_back=lambda x: self.go_back(),
            mode_icon='cart',
            on_right=self._on_prod_header_right_tap,
        )
        header_container.add_widget(self.prod_toolbar)

        self.prod_search_layout = MDBoxLayout(
            orientation='horizontal',
            padding=[dp(12), dp(10), dp(12), dp(6)],
            spacing=dp(8),
            size_hint_y=None,
            height=dp(62),
            md_bg_color=(1, 1, 1, 1),
        )
        search_card = MDCard(
            orientation='horizontal',
            size_hint_x=1,
            size_hint_y=None,
            height=dp(46),
            radius=[12],
            elevation=0,
            md_bg_color=(0.95, 0.96, 0.98, 1),
            line_color=(0.86, 0.88, 0.93, 1),
            line_width=1,
            padding=[dp(12), 0, dp(8), 0],
            spacing=dp(6),
            pos_hint={'center_y': 0.5},
        )
        search_card.add_widget(
            MDIcon(
                icon='magnify',
                theme_text_color='Secondary',
                font_size='20sp',
                size_hint_x=None,
                width=dp(22),
                pos_hint={'center_y': 0.5},
            )
        )
        self.search_field = SmartTextField(
            hint_text='Rechercher...',
            mode='line',
            line_color_normal=(0, 0, 0, 0),
            line_color_focus=(0, 0, 0, 0),
            pos_hint={'center_y': 0.5},
        )
        self.search_field.bind(text=self.filter_products)
        search_card.add_widget(self.search_field)
        self.prod_search_layout.add_widget(search_card)

        self.btn_scan_prod = self._ui_icon_pill(
            'barcode-scan',
            (0.93, 0.95, 0.98, 1),
            (0.15, 0.25, 0.4, 1),
            on_release=self.open_barcode_scanner,
            size_dp=46,
            radius=12,
            icon_size='24sp',
            border_color=(0.86, 0.88, 0.93, 1),
        )
        self.prod_search_layout.add_widget(self.btn_scan_prod)

        self.btn_add_prod = self._ui_icon_pill(
            'plus',
            (0.0, 0.65, 0.25, 1),
            (1, 1, 1, 1),
            on_release=lambda x: self.show_manage_product_dialog(None),
            size_dp=46,
            radius=12,
            icon_size='26sp',
        )
        self.prod_search_layout.add_widget(self.btn_add_prod)
        header_container.add_widget(self.prod_search_layout)

        self.selected_family_filter = FAM_ALL
        filter_box = MDBoxLayout(orientation='vertical', size_hint_y=None, height=dp(52), padding=[dp(12), 0, dp(12), dp(8)])
        family_card = MDCard(
            size_hint=(1, 1),
            radius=[12],
            md_bg_color=(0.95, 0.96, 0.98, 1),
            line_color=(0.86, 0.88, 0.93, 1),
            line_width=1,
            elevation=0,
            ripple_behavior=True,
            on_release=self.open_filter_menu,
        )
        card_content = MDBoxLayout(orientation='horizontal', padding=[dp(12), 0, dp(10), 0], spacing=dp(8))
        card_content.add_widget(
            MDIcon(
                icon='shape-outline',
                theme_text_color='Primary',
                font_size='19sp',
                size_hint_x=None,
                width=dp(22),
                pos_hint={'center_y': 0.5},
            )
        )
        self.btn_main_family_filter = MDLabel(
            text=FAM_ALL,
            theme_text_color='Custom',
            text_color=(0.15, 0.17, 0.22, 1),
            font_style='Subtitle2',
            bold=True,
            halign='left',
            valign='center',
            font_name='ArabicFont',
        )
        card_content.add_widget(self.btn_main_family_filter)
        card_content.add_widget(MDIcon(icon='chevron-down', pos_hint={'center_y': 0.5}, theme_text_color='Secondary', size_hint_x=None, width=dp(22)))
        family_card.add_widget(card_content)
        filter_box.add_widget(family_card)
        header_container.add_widget(filter_box)
        header_container.add_widget(MDSeparator(height=dp(1), color=(0.89, 0.91, 0.94, 1)))
        root_layout.add_widget(header_container)

        self.rv_products = ProductRecycleView()
        self.rv_products.size_hint_y = 1
        root_layout.add_widget(self.rv_products)

        self.cart_bar = MDCard(
            size_hint_y=None,
            height=dp(60),
            padding=[dp(16), dp(8)],
            md_bg_color=(0.09, 0.44, 0.84, 1),
            radius=[18, 18, 0, 0],
            ripple_behavior=True,
            on_release=self.open_cart_screen,
            elevation=2,
        )
        cart_box = MDBoxLayout(orientation='horizontal', spacing=dp(10))
        cart_box.add_widget(
            MDIcon(
                icon='cart-outline',
                theme_text_color='Custom',
                text_color=(1, 1, 1, 1),
                font_size='23sp',
                size_hint_x=None,
                width=dp(25),
                pos_hint={'center_y': 0.5},
            )
        )
        self.lbl_cart_count = MDLabel(
            text='PANIER (0)',
            theme_text_color='Custom',
            text_color=(1, 1, 1, 1),
            bold=True,
            halign='left',
            valign='middle',
            size_hint_x=0.48,
            font_style='Subtitle1',
        )
        self.lbl_cart_total = MDLabel(
            text='0,00 DA',
            theme_text_color='Custom',
            text_color=(1, 1, 1, 1),
            bold=True,
            halign='right',
            valign='middle',
            font_style='H6',
            size_hint_x=0.52,
        )
        cart_box.add_widget(self.lbl_cart_count)
        cart_box.add_widget(self.lbl_cart_total)
        cart_box.add_widget(
            MDIcon(
                icon='chevron-right',
                theme_text_color='Custom',
                text_color=(1, 1, 1, 0.9),
                font_size='23sp',
                size_hint_x=None,
                width=dp(22),
                pos_hint={'center_y': 0.5},
            )
        )
        self.cart_bar.add_widget(cart_box)
        root_layout.add_widget(self.cart_bar)
        screen.add_widget(root_layout)
        return screen

    def open_mode(self, mode: str, skip_dialog: bool = False):
        self.current_mode = mode
        if not skip_dialog:
            self.cart = []
            self.selected_entity = None
            self.editing_transaction_key = None
            self.current_editing_server_id = None
            self.editing_payment_amount = None
            self.editing_payment_method = ''
            self.current_editing_date = None
            self.original_doc_type = None
            self.forced_miroir_data = None
        self.selected_location = LOC_STORE
        self.update_cart_button()

        titles = {
            'sale': 'Bon de Vente',
            'purchase': "Bon d'Achat",
            'return_sale': 'Retour Client',
            'return_purchase': 'Retour Fournisseur',
            'transfer': 'Transfert de Stock',
            'manage_products': 'Produits',
            'invoice_sale': 'Facture Vente',
            'invoice_purchase': 'Facture Achat',
            'proforma': 'Facture Proforma',
            'order_purchase': 'Bon de Commande',
            'stock_in': "Bon d'Entrée",
            'stock_out': 'Bon de Sortie',
            'request_stock': 'Demande de Stock',
        }
        colors = {
            'sale': 'Green',
            'purchase': 'Orange',
            'return_sale': 'Red',
            'return_purchase': 'Teal',
            'transfer': 'Purple',
            'manage_products': 'Blue',
            'invoice_sale': 'Blue',
            'invoice_purchase': 'DeepOrange',
            'proforma': 'Purple',
            'order_purchase': 'Teal',
            'stock_in': 'Teal',
            'stock_out': 'Brown',
            'request_stock': 'Blue',
        }
        mode_styles = {
            'sale': ((0.06, 0.56, 0.24, 1), 'account-switch-outline'),
            'purchase': ((0.88, 0.42, 0.0, 1), 'account-switch-outline'),
            'invoice_sale': ((0.09, 0.44, 0.84, 1), 'account-switch-outline'),
            'invoice_purchase': ((0.76, 0.14, 0.22, 1), 'account-switch-outline'),
            'proforma': ((0.5, 0.12, 0.65, 1), 'account-switch-outline'),
            'order_purchase': ((0.0, 0.5, 0.52, 1), 'account-switch-outline'),
            'return_sale': ((0.82, 0.12, 0.12, 1), 'account-switch-outline'),
            'return_purchase': ((0.0, 0.55, 0.55, 1), 'account-switch-outline'),
            'stock_in': ((0.15, 0.38, 0.75, 1), 'account-switch-outline'),
            'stock_out': ((0.48, 0.28, 0.12, 1), 'account-switch-outline'),
            'transfer': ((0.5, 0.1, 0.58, 1), 'swap-horizontal'),
            'request_stock': ((0.09, 0.44, 0.84, 1), 'truck-delivery'),
            'manage_products': ((0.09, 0.44, 0.84, 1), 'shape-outline'),
        }
        hdr_col, hdr_ico = mode_styles.get(mode, ((0.09, 0.44, 0.84, 1), 'cart'))

        self.prod_toolbar.title = titles.get(mode, 'Produits')
        self.prod_toolbar.md_bg_color = hdr_col
        self.prod_toolbar.mode_icon = hdr_ico
        if mode == 'manage_products':
            self.prod_toolbar.subtitle = 'Catalogue & Stock'
        elif mode == 'request_stock':
            self.prod_toolbar.subtitle = 'Demande pour VAN'
        elif mode == 'transfer':
            if self.user_sales_mode == LOC_TRUCK:
                self.prod_toolbar.subtitle = 'Magasin  >>>  VAN'
            else:
                self.prod_toolbar.subtitle = 'Magasin  >>>  Dépôt'
        elif self.selected_entity:
            is_supp = mode in ('purchase', 'return_purchase', 'invoice_purchase', 'order_purchase', 'stock_in')
            self.prod_toolbar.subtitle = f"{'Fournisseur' if is_supp else 'Client'} : {self.fix_text(self.selected_entity.get('name', ''))}"
        else:
            self.prod_toolbar.subtitle = ''

        self.theme_cls.primary_palette = colors.get(mode, 'Blue')
        self.cart_bar.md_bg_color = hdr_col
        self.selected_family_filter = FAM_ALL
        if hasattr(self, 'btn_main_family_filter'):
            self.btn_main_family_filter.text = FAM_ALL

        if mode == 'manage_products':
            if self.btn_add_prod not in self.prod_search_layout.children:
                self.prod_search_layout.add_widget(self.btn_add_prod)
            if self.btn_scan_prod in self.prod_search_layout.children:
                self.prod_search_layout.remove_widget(self.btn_scan_prod)
            self.cart_bar.opacity = 0
            self.cart_bar.disabled = True
            self.cart_bar.height = 0
        else:
            if self.btn_add_prod in self.prod_search_layout.children:
                self.prod_search_layout.remove_widget(self.btn_add_prod)
            if self.btn_scan_prod not in self.prod_search_layout.children:
                self.prod_search_layout.add_widget(self.btn_scan_prod)
            self.cart_bar.opacity = 1
            self.cart_bar.disabled = False
            self.cart_bar.height = dp(60)

        if self.user_sales_mode == LOC_TRUCK and self.is_seller_mode:
            if mode == 'return_sale':
                if self.all_products_rc:
                    self.all_products_raw = list(self.all_products_rc)
                elif self.cache_store.exists('products_rc'):
                    self.all_products_raw = self._unwrap_product_list(self.cache_store.get('products_rc').get('data', []))
                else:
                    self.all_products_raw = []
            else:
                if self.all_products_truck is not None:
                    self.all_products_raw = list(self.all_products_truck)
                elif self.cache_store.exists('products'):
                    self.all_products_raw = self._unwrap_product_list(self.cache_store.get('products').get('data', []))

        self.prepare_products_for_rv(self.all_products_raw)

        def _enter_products_screen():
            self.sm.current = 'products'
            if hasattr(self, 'search_field') and self.search_field:
                self.search_field.set_raw_value('')
                self.search_field.focus = False
            if self.is_server_reachable:
                self.fetch_store_info()
                self.fetch_products(target_mode=mode)
                if mode not in ('transfer', 'manage_products', 'request_stock'):
                    e_type = 'supplier' if mode in ('purchase', 'return_purchase', 'invoice_purchase', 'order_purchase', 'stock_in') else 'account'
                    self.fetch_entities(e_type)
            elif not self.all_products_raw:
                self.load_products_from_cache()

        modes_requiring_entity = (
            'sale', 'purchase', 'return_sale', 'return_purchase',
            'invoice_sale', 'invoice_purchase', 'proforma', 'order_purchase',
            'stock_in', 'stock_out',
        )
        if mode in modes_requiring_entity and not skip_dialog:
            e_type = 'supplier' if mode in ('purchase', 'return_purchase', 'invoice_purchase', 'order_purchase', 'stock_in') else 'account'
            if self.is_server_reachable:
                self.fetch_entities(e_type)
            self.show_entity_selection_dialog(None, next_action=_enter_products_screen)
        else:
            _enter_products_screen()

    @staticmethod
    def _unwrap_product_list(res) -> list:
        if isinstance(res, dict):
            if isinstance(res.get('data'), list):
                return res['data']
            if isinstance(res.get('products'), list):
                return res['products']
            return list(res.values())
        return res if isinstance(res, list) else []

    def fetch_products(self, target_mode=None, category_filter: str = ''):
        self._fetch_seq = getattr(self, '_fetch_seq', 0) + 1
        seq = self._fetch_seq
        mode_val = target_mode if target_mode is not None else self.current_mode
        base_api = self.api_base
        encoded_user = urllib.parse.quote(self.current_user_name)
        encoded_mode = urllib.parse.quote(str(mode_val or ''))
        encoded_cat = urllib.parse.quote(str(category_filter or ''))
        is_filtered = bool(category_filter)
        headers = ApiClient.build_headers()

        def _worker():
            offset = 0
            page_limit = 200
            total_fetched = 0
            seen_ids = set()

            while seq == getattr(self, '_fetch_seq', 0):
                url = (
                    f'{base_api}/api/products?username={encoded_user}'
                    f'&mode={encoded_mode}&offset={offset}&limit={page_limit}'
                )
                if encoded_cat:
                    url += f'&category={encoded_cat}'
                try:
                    res = requests.get(url, headers=headers, timeout=15, verify=False)
                    if res.status_code != 200 or seq != getattr(self, '_fetch_seq', 0):
                        break
                    payload = res.json()
                    total_server = int(payload.get('total', 0) or 0) if isinstance(payload, dict) else 0
                    raw_batch = self._unwrap_product_list(payload)
                    if not raw_batch:
                        if offset == 0:
                            Clock.schedule_once(
                                lambda dt: self.on_products_loaded(
                                    None, [], fetched_mode=mode_val,
                                    is_filtered=is_filtered, is_append=False,
                                    is_final=True, fetch_seq=seq,
                                ),
                                0,
                            )
                        break

                    unique_batch = []
                    for p in raw_batch:
                        pid = str(p.get('id', ''))
                        if pid not in seen_ids:
                            seen_ids.add(pid)
                            unique_batch.append(p)

                    total_fetched += len(raw_batch)
                    is_final = (
                        len(raw_batch) < page_limit
                        or (total_server > 0 and total_fetched >= total_server)
                    )
                    is_append = offset > 0

                    Clock.schedule_once(
                        lambda dt, b=unique_batch, app=is_append, fin=is_final: self.on_products_loaded(
                            None, b, fetched_mode=mode_val,
                            is_filtered=is_filtered, is_append=app,
                            is_final=fin, fetch_seq=seq,
                        ),
                        0,
                    )

                    if is_final:
                        break
                    offset += len(raw_batch)
                except Exception:
                    break

        threading.Thread(target=_worker, daemon=True).start()

    def _get_cart_product_ids(self) -> set:
        return {
            str(item.get('id', ''))
            for item in (self.cart or [])
            if item.get('id') is not None and not ServerProtocol.is_default_product(item)
        }

    def _hide_cart_products_from_rv(self):
        cart_ids = self._get_cart_product_ids()
        if not cart_ids:
            return

        removed_before_offset = 0
        new_source = []
        for idx, p in enumerate(self.current_product_list_source):
            pid_str = str(p.get('id', ''))
            if not ServerProtocol.is_default_product(p) and pid_str in cart_ids:
                if idx < self.current_page_offset:
                    removed_before_offset += 1
            else:
                new_source.append(p)
        self.current_product_list_source = new_source
        self.current_page_offset = max(0, self.current_page_offset - removed_before_offset)

        if self.rv_products:
            self.rv_products.data = [
                row for row in self.rv_products.data
                if ServerProtocol.is_default_product(row.get('raw_data'))
                or str((row.get('raw_data') or {}).get('id', '')) not in cart_ids
            ]
            self.rv_products.refresh_from_data()
            if (
                len(self.rv_products.data) < 15
                and self.current_page_offset < len(self.current_product_list_source)
                and not self.is_loading_more
            ):
                self.load_more_products(reset=False)

    def _refresh_products_view_preserving_filters(self):
        current_q = (
            self.search_field.get_value().strip()
            if getattr(self, 'search_field', None)
            else ''
        )
        if current_q:
            self._start_background_search(current_q)
            return

        is_remote = self.current_mode in (
            'remote_transfer_out', 'remote_transfer_in',
            'remote_return_client', 'remote_return_supplier',
        )
        if is_remote:
            if self.current_mode in ('remote_transfer_in', 'remote_return_client'):
                base_list = getattr(self, 'remote_filtered_products_in', [])
            else:
                base_list = getattr(self, 'remote_filtered_products_out', [])
        else:
            base_list = self.all_products_raw

        cat_name = getattr(self, 'selected_family_filter', FAM_ALL)
        if cat_name not in ('Tout', FAM_ALL, ''):
            base_list = [
                p for p in base_list
                if str(p.get('category', '')).strip() == cat_name.strip()
            ]
        self.prepare_products_for_rv(base_list)

    def on_products_loaded(self, req, res, fetched_mode=None, is_filtered=False, is_append=False, is_final=True, fetch_seq=None):
        if fetch_seq is not None and fetch_seq != getattr(self, '_fetch_seq', 0):
            return
        products = self._unwrap_product_list(res)
        eff_mode = fetched_mode if fetched_mode is not None else self.current_mode
        is_truck_seller = self.user_sales_mode == LOC_TRUCK and self.is_seller_mode
        is_rc_truck = is_truck_seller and eff_mode == 'return_sale'
        is_req_truck = is_truck_seller and eff_mode == 'request_stock'

        if not is_append:
            if is_rc_truck:
                if not is_filtered:
                    self.all_products_rc = list(products)
            elif not is_req_truck:
                if not is_filtered:
                    self.all_products_truck = list(products)
            if self.current_mode == eff_mode:
                self.all_products_raw = list(products)
        else:
            existing_ids = {str(p.get('id', '')) for p in self.all_products_raw}
            new_items = [p for p in products if str(p.get('id', '')) not in existing_ids]
            if self.current_mode == eff_mode and new_items:
                self.all_products_raw.extend(new_items)
            if is_rc_truck and not is_filtered:
                rc_ids = {str(p.get('id', '')) for p in self.all_products_rc}
                self.all_products_rc.extend([p for p in products if str(p.get('id', '')) not in rc_ids])
            elif not is_req_truck and not is_filtered:
                if self.all_products_truck is None:
                    self.all_products_truck = []
                tr_ids = {str(p.get('id', '')) for p in self.all_products_truck}
                self.all_products_truck.extend([p for p in products if str(p.get('id', '')) not in tr_ids])

        if is_final and not is_filtered:
            if is_rc_truck:
                rc_copy = list(self.all_products_rc)
                Clock.schedule_once(lambda dt: self.cache_store.put('products_rc', data=rc_copy), 0.1)
            elif not is_req_truck:
                tr_copy = list(self.all_products_truck or [])
                Clock.schedule_once(lambda dt: self.cache_store.put('products', data=tr_copy), 0.1)

        if self.current_mode != eff_mode:
            return

        current_q = self.search_field.get_value().strip() if hasattr(self, 'search_field') and self.search_field else ''
        if current_q:
            if is_final or not is_append:
                self._start_background_search(current_q)
            return

        if not is_append:
            self.prepare_products_for_rv(self.all_products_raw)
        else:
            hide_unlimited_modes = (
                'request_stock',
                'transfer',
                'purchase',
                'invoice_purchase',
                'order_purchase',
                'return_purchase',
                'stock_in',
                'stock_out',
                'remote_transfer_out',
                'remote_transfer_in',
                'remote_return_client',
                'remote_return_supplier',
            )
            hide_unlimited = (
                self.current_mode in hide_unlimited_modes
                or (is_truck_seller and self.current_mode == 'return_sale')
            )
            allowed_autre_modes = (
                'sale', 'invoice_sale', 'proforma', 'order_purchase',
                'return_sale', 'stock_in', 'stock_out',
            )
            is_truck_mode = self.user_sales_mode == LOC_TRUCK
            src_ids = {str(p.get('id', '')) for p in self.current_product_list_source}
            cart_ids = self._get_cart_product_ids()

            for p in products:
                if str(p.get('id', '')) in src_ids:
                    continue
                if not ServerProtocol.is_default_product(p) and str(p.get('id', '')) in cart_ids:
                    continue
                if ServerProtocol.is_default_product(p):
                    if self.current_mode not in allowed_autre_modes or is_truck_mode:
                        continue
                s_context = FinancialEngine.to_decimal(p.get('stock', 0))
                s_store = FinancialEngine.to_decimal(p.get('stock_store', s_context))
                s_wh = FinancialEngine.to_decimal(p.get('stock_warehouse', 0))
                is_unlim = (
                    s_context <= UNLIMITED_STOCK_THRESHOLD
                    or s_store <= UNLIMITED_STOCK_THRESHOLD
                    or s_wh <= UNLIMITED_STOCK_THRESHOLD
                )
                if hide_unlimited and is_unlim:
                    continue
                if self.current_mode == 'transfer' and (s_context + s_wh) < 0:
                    continue
                src_ids.add(str(p.get('id', '')))
                self.current_product_list_source.append(p)

            if self.rv_products and len(self.rv_products.data) < self.batch_size:
                if self.current_page_offset < len(self.current_product_list_source) and not self.is_loading_more:
                    self.load_more_products(reset=False)

    def load_products_from_cache(self):
        cache_key = 'products'
        if self.current_mode == 'return_sale' and self.user_sales_mode == LOC_TRUCK and self.is_seller_mode:
            if self.cache_store.exists('products_rc'):
                cache_key = 'products_rc'
        if self.cache_store.exists(cache_key):
            cached = self._unwrap_product_list(self.cache_store.get(cache_key).get('data', []))
            self.all_products_raw = cached
            self.prepare_products_for_rv(self.all_products_raw)

    def fetch_categories(self):
        if self.is_server_reachable:
            UrlRequest(f'{self.api_base}/api/categories', on_success=self._on_categories_loaded)

    def _on_categories_loaded(self, req, res):
        cats = res if isinstance(res, list) else []
        self.all_categories = ['Tout'] + cats

    def open_filter_menu(self, instance):
        if not self.all_categories:
            self.all_categories = ['Tout']
            self.fetch_categories()
        selectable = [c for c in self.all_categories if c not in ('Tout', FAM_ALL)]
        full_list = [FAM_ALL] + selectable
        current_fam = getattr(self, 'selected_family_filter', FAM_ALL)
        if current_fam == 'Tout':
            current_fam = FAM_ALL
        options = [
            {
                'label': self.fix_text(fam),
                'code': fam,
                'icon': 'shape-outline' if fam == FAM_ALL else 'tag-outline',
                'color': (0.45, 0.48, 0.55, 1),
            }
            for fam in full_list
        ]
        self.filter_dialog = self._ui_filter_menu('Filtrer par famille', options, current_fam, self.apply_filter)

    def apply_filter(self, category_name: str):
        self.selected_family_filter = category_name
        if hasattr(self, 'btn_main_family_filter'):
            self.btn_main_family_filter.text = self.fix_text(category_name)
        self.notify(f'Filtre : {self.fix_text(category_name)}', 'info')

        is_remote = self.current_mode in ('remote_transfer_out', 'remote_transfer_in', 'remote_return_client', 'remote_return_supplier')
        if self.is_server_reachable and not is_remote:
            cat_param = category_name if category_name not in ('Tout', FAM_ALL) else ''
            self.fetch_products(target_mode=self.current_mode, category_filter=cat_param)
        else:
            if is_remote:
                if self.current_mode in ('remote_transfer_in', 'remote_return_client'):
                    base_list = getattr(self, 'remote_filtered_products_in', [])
                else:
                    base_list = getattr(self, 'remote_filtered_products_out', [])
            elif self.user_sales_mode == LOC_TRUCK and self.is_seller_mode:
                base_list = self.all_products_rc if self.current_mode == 'return_sale' else (self.all_products_truck or self.all_products_raw)
            else:
                base_list = self.all_products_truck if self.all_products_truck else self.all_products_raw
            if category_name in ('Tout', FAM_ALL):
                filtered = base_list
            else:
                filtered = [p for p in base_list if str(p.get('category', '')).strip() == category_name.strip()]
            self.prepare_products_for_rv(filtered)

    def get_cached_image_url(self, image_path_from_server: str) -> str:
        if not image_path_from_server:
            return ''
        filename = os.path.basename(str(image_path_from_server).replace('\\', '/'))
        if not filename:
            return ''
        cache_dir = getattr(self, 'image_cache_dir', os.path.join(self.user_data_dir, 'img_cache'))
        os.makedirs(cache_dir, exist_ok=True)
        local_path = os.path.join(cache_dir, filename)
        if os.path.exists(local_path) and os.path.getsize(local_path) > 0:
            return local_path
        if not self.is_server_reachable:
            return ''
        clean_path = str(image_path_from_server).replace('\\', '/')
        server_url = f'{self.api_base}/api/images/{urllib.parse.quote(clean_path)}'

        lock = getattr(self, '_img_dl_lock', None)
        if lock is None:
            lock = threading.Lock()
            self._img_dl_lock = lock
        downloading = getattr(self, '_downloading_images', None)
        if downloading is None:
            downloading = set()
            self._downloading_images = downloading

        should_download = False
        with lock:
            if local_path not in downloading:
                downloading.add(local_path)
                should_download = True

        if should_download:
            def _release_dl(lp=local_path):
                with lock:
                    downloading.discard(lp)

            UrlRequest(
                server_url,
                req_headers={'Accept': 'image/*, */*'},
                on_success=lambda r, res, lp=local_path: self._save_cached_image(lp, res),
                on_failure=lambda r, e, lp=local_path: _release_dl(lp),
                on_error=lambda r, e, lp=local_path: _release_dl(lp),
            )
        return ''

    def _save_cached_image(self, local_path: str, raw_bytes):
        lock = getattr(self, '_img_dl_lock', None)
        downloading = getattr(self, '_downloading_images', None)
        if downloading is not None:
            if lock is not None:
                with lock:
                    downloading.discard(local_path)
            else:
                downloading.discard(local_path)
        if not isinstance(raw_bytes, bytes) or len(raw_bytes) <= 64:
            return
        if raw_bytes[:32].lstrip().startswith((b'{', b'[', b'<')):
            return
        tmp_path = f'{local_path}.tmp'
        try:
            with open(tmp_path, 'wb') as f:
                f.write(raw_bytes)
            os.replace(tmp_path, local_path)
            self._on_product_image_cached(local_path)
            Clock.schedule_once(lambda dt, lp=local_path: self._on_product_image_cached(lp), 0.15)
        except Exception:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except Exception:
                pass

    @mainthread
    def _on_product_image_cached(self, local_path: str):
        rv = getattr(self, 'rv_products', None)
        if not rv or not rv.data:
            return
        target_name = os.path.basename(local_path)
        changed = False
        for row in rv.data:
            raw = row.get('raw_data') or {}
            img_path = raw.get('image', '')
            if img_path and os.path.basename(str(img_path).replace('\\', '/')) == target_name:
                if row.get('image_url') != local_path:
                    row['image_url'] = local_path
                    changed = True
        if changed:
            rv.refresh_from_data()

    def prepare_products_for_rv(self, products_list: list):
        raw_list = self._unwrap_product_list(products_list)
        hide_unlimited_modes = (
            'request_stock',
            'transfer',
            'purchase',
            'invoice_purchase',
            'order_purchase',
            'return_purchase',
            'stock_in',
            'stock_out',
            'remote_transfer_out',
            'remote_transfer_in',
            'remote_return_client',
            'remote_return_supplier',
        )
        hide_unlimited = (
            self.current_mode in hide_unlimited_modes
            or (self.user_sales_mode == LOC_TRUCK and self.current_mode == 'return_sale')
        )
        allowed_autre_modes = (
            'sale', 'invoice_sale', 'proforma', 'order_purchase',
            'return_sale', 'stock_in', 'stock_out',
        )
        is_truck_mode = self.user_sales_mode == LOC_TRUCK
        cart_ids = self._get_cart_product_ids()

        filtered_list = []
        for p in raw_list:
            if not ServerProtocol.is_default_product(p) and str(p.get('id', '')) in cart_ids:
                continue
            if ServerProtocol.is_default_product(p):
                if self.current_mode not in allowed_autre_modes or is_truck_mode:
                    continue
            s_context = FinancialEngine.to_decimal(p.get('stock', 0))
            s_store = FinancialEngine.to_decimal(p.get('stock_store', s_context))
            s_wh = FinancialEngine.to_decimal(p.get('stock_warehouse', 0))
            is_unlim = (
                s_context <= UNLIMITED_STOCK_THRESHOLD
                or s_store <= UNLIMITED_STOCK_THRESHOLD
                or s_wh <= UNLIMITED_STOCK_THRESHOLD
            )
            if hide_unlimited and is_unlim:
                continue
            if self.current_mode == 'transfer' and (s_context + s_wh) < 0:
                continue
            filtered_list.append(p)

        self.current_product_list_source = filtered_list
        self.current_page_offset = 0
        self.is_loading_more = False
        if self.rv_products:
            self.rv_products.loading_lock = False
            self.rv_products.refresh_from_data()
        self.load_more_products(reset=True)

    def load_more_products(self, reset: bool = False):
        if self.is_loading_more and not reset:
            return
        if reset:
            self.current_page_offset = 0
            self.is_loading_more = False
            if self.rv_products:
                self.rv_products.loading_lock = False
                self.rv_products.scroll_y = 1.0
                self.rv_products.data = []

        total_items = len(self.current_product_list_source)
        if self.current_page_offset >= total_items:
            self.is_loading_more = False
            if self.rv_products:
                self.rv_products.loading_lock = False
            return
        self.is_loading_more = True
        start = self.current_page_offset
        self.batch_size = 50
        end = min(start + self.batch_size, total_items)
        batch = self.current_product_list_source[start:end]
        threading.Thread(target=self._process_batch_data, args=(batch, reset, len(batch)), daemon=True).start()

    def _build_product_rv_rows(self, products_list: list) -> list:
        rv_data = []
        is_sale_or_manage = self.current_mode in ('sale', 'return_sale', 'invoice_sale', 'proforma', 'manage_products')
        is_transfer = self.current_mode in ('transfer', 'remote_transfer_out', 'remote_transfer_in')
        is_request = self.current_mode == 'request_stock'
        is_order_purchase = self.current_mode == 'order_purchase'
        is_stock_io = self.current_mode in ('stock_in', 'stock_out')
        allowed_autre_modes = ('sale', 'invoice_sale', 'proforma', 'order_purchase', 'return_sale', 'stock_in', 'stock_out')
        is_truck_mode = self.user_sales_mode == LOC_TRUCK
        hide_unlimited_modes = (
            'request_stock',
            'transfer',
            'purchase',
            'invoice_purchase',
            'order_purchase',
            'return_purchase',
            'stock_in',
            'stock_out',
            'remote_transfer_out',
            'remote_transfer_in',
            'remote_return_client',
            'remote_return_supplier',
        )
        hide_unlimited = (
            self.current_mode in hide_unlimited_modes
            or (is_truck_mode and self.current_mode == 'return_sale')
        )

        for p in products_list:
            try:
                if ServerProtocol.is_default_product(p):
                    if self.current_mode not in allowed_autre_modes or is_truck_mode:
                        continue

                name = self.fix_text(str(p.get('name', '')))
                s_context = FinancialEngine.to_decimal(p.get('stock', 0))
                s_store = FinancialEngine.to_decimal(p.get('stock_store', s_context))
                s_wh = FinancialEngine.to_decimal(p.get('stock_warehouse', 0))
                total_stock = s_context + s_wh
                is_unlim = (
                    s_context <= UNLIMITED_STOCK_THRESHOLD
                    or s_store <= UNLIMITED_STOCK_THRESHOLD
                    or s_wh <= UNLIMITED_STOCK_THRESHOLD
                )

                if hide_unlimited and is_unlim:
                    continue
                if self.current_mode == 'transfer' and total_stock < 0:
                    continue

                image_url = self.get_cached_image_url(p.get('image', ''))

                price_fmt = ''
                stock_text = ''
                p_color = [0.06, 0.56, 0.24, 1]
                icon_name = 'package-variant'
                icon_color = [0, 0.6, 0.2, 1]
                thumb_bg = [0.93, 0.96, 1, 1]
                stock_color = [0.08, 0.45, 0.2, 1]
                stock_bg = [0.91, 0.97, 0.92, 1]

                if ServerProtocol.is_default_product(p):
                    is_qty_only = is_stock_io or is_order_purchase
                    price_fmt = 'Qté Libre' if is_qty_only else 'Prix Libre'
                    p_color = [0, 0.4, 0.8, 1]
                    icon_name = 'pencil-plus'
                    icon_color = [0, 0.4, 0.8, 1]
                    thumb_bg = [0.91, 0.95, 1, 1]
                    stock_text = 'Illimité'
                    stock_color = [0.08, 0.42, 0.78, 1]
                    stock_bg = [0.91, 0.95, 1, 1]
                elif is_request:
                    price_fmt = f'Mag : {FinancialEngine.format_qty(s_store)}'
                    p_color = [0, 0.4, 0.7, 1]
                    stock_text = f'VAN : {FinancialEngine.format_qty(s_context)}'
                    stock_color = [0.15, 0.2, 0.3, 1]
                    stock_bg = [0.94, 0.95, 0.97, 1]
                    if not is_unlim and s_store <= 0:
                        icon_name = 'package-variant-closed'
                        icon_color = [0.8, 0, 0, 1]
                        thumb_bg = [1, 0.93, 0.93, 1]
                elif is_transfer:
                    price_val = FinancialEngine.to_decimal(p.get('price', 0))
                    price_fmt = FinancialEngine.format_money(price_val)
                    p_color = [0.5, 0, 0.5, 1] if p.get('has_promo') else [0, 0.6, 0.2, 1]
                    if is_unlim:
                        stock_text = 'Illimité'
                        stock_color = [0.08, 0.42, 0.78, 1]
                        stock_bg = [0.91, 0.95, 1, 1]
                    elif s_wh != 0:
                        stock_text = f'Mag : {FinancialEngine.format_qty(s_context)} | Dép : {FinancialEngine.format_qty(s_wh)}'
                    else:
                        stock_text = f'Mag : {FinancialEngine.format_qty(s_context)}'
                elif is_order_purchase:
                    price_fmt = f'Disp : {FinancialEngine.format_qty(s_context)}'
                    p_color = [0, 0.5, 0.5, 1]
                    stock_text = 'Illimité' if is_unlim else f'Qté : {FinancialEngine.format_qty(s_context)}'
                    stock_color = [0.2, 0.25, 0.32, 1]
                    stock_bg = [0.94, 0.95, 0.97, 1]
                else:
                    if is_sale_or_manage:
                        price_val = FinancialEngine.to_decimal(p.get('price', 0))
                        if p.get('has_promo'):
                            p_color = [0, 0.2, 0.8, 1]
                            icon_name = 'sale'
                            icon_color = [0.9, 0.1, 0.1, 1]
                            thumb_bg = [1, 0.92, 0.92, 1]
                        else:
                            p_color = [0, 0.6, 0.2, 1]
                    else:
                        raw_p = p.get('purchase_price')
                        if raw_p is None:
                            raw_p = p.get('price', 0)
                        price_val = FinancialEngine.to_decimal(raw_p)
                        p_color = [0.9, 0.5, 0, 1]
                        thumb_bg = [1, 0.96, 0.9, 1]
                        icon_color = [0.9, 0.5, 0, 1]
                    price_fmt = FinancialEngine.format_money(price_val)
                    if is_unlim:
                        stock_text = 'Illimité'
                        stock_color = [0.08, 0.42, 0.78, 1]
                        stock_bg = [0.91, 0.95, 1, 1]
                    elif is_truck_mode or is_stock_io:
                        stock_text = f'Qté : {FinancialEngine.format_qty(s_context)}'
                    elif s_wh != 0:
                        stock_text = f'Qté : {FinancialEngine.format_qty(s_context)} | Dép : {FinancialEngine.format_qty(s_wh)}'
                    else:
                        stock_text = f'Qté : {FinancialEngine.format_qty(s_context)}'

                if not ServerProtocol.is_default_product(p) and not is_request and not is_unlim and total_stock <= 0:
                    stock_color = [0.8, 0.1, 0.1, 1]
                    stock_bg = [1, 0.92, 0.92, 1]
                    if not (is_sale_or_manage and p.get('has_promo')):
                        icon_name = 'package-variant-closed'
                        icon_color = [0.8, 0, 0, 1]
                        thumb_bg = [1, 0.93, 0.93, 1]

                rv_data.append({
                    'text_name': name,
                    'text_price': price_fmt,
                    'text_stock': stock_text,
                    'icon_name': icon_name,
                    'icon_color': icon_color,
                    'price_color': p_color,
                    'stock_color': stock_color,
                    'stock_bg': stock_bg,
                    'thumb_bg': thumb_bg,
                    'image_url': image_url,
                    'raw_data': p,
                })
            except Exception:
                continue
        return rv_data

    def _process_batch_data(self, batch: list, reset: bool = False, batch_len: int = None):
        rv_data = self._build_product_rv_rows(batch)
        consumed = batch_len if batch_len is not None else len(batch)
        self._append_to_rv(rv_data, reset, consumed)

    @mainthread
    def _append_to_rv(self, new_data: list, reset: bool = False, consumed_len: int = None):
        if not self.rv_products:
            self.is_loading_more = False
            return
        cart_ids = self._get_cart_product_ids()
        if cart_ids:
            new_data = [
                row for row in new_data
                if ServerProtocol.is_default_product(row.get('raw_data'))
                or str((row.get('raw_data') or {}).get('id', '')) not in cart_ids
            ]
        step_len = consumed_len if consumed_len is not None else len(new_data)
        if reset:
            self.current_page_offset = step_len
        else:
            self.current_page_offset += step_len
        self._preserve_rv_scroll_on_append(self.rv_products, new_data, reset)
        self.is_loading_more = False

    def filter_products(self, instance, text):
        query = instance.get_value() if hasattr(instance, 'get_value') else text
        if self._search_event:
            self._search_event.cancel()
        self._search_event = Clock.schedule_once(lambda dt: self._start_background_search(query), 0.25)

    def _start_background_search(self, query: str):
        self._search_seq = getattr(self, '_search_seq', 0) + 1
        seq = self._search_seq
        expected_mode = self.current_mode
        threading.Thread(target=self._search_worker, args=(query, seq, expected_mode), daemon=True).start()

    def _search_worker(self, query: str, search_seq: int = 0, expected_mode: str = None):
        if expected_mode is None:
            expected_mode = self.current_mode
        base_list = self.all_products_raw
        if expected_mode in ('remote_transfer_out', 'remote_transfer_in', 'remote_return_client', 'remote_return_supplier'):
            if expected_mode in ('remote_transfer_in', 'remote_return_client'):
                base_list = getattr(self, 'remote_filtered_products_in', [])
            else:
                base_list = getattr(self, 'remote_filtered_products_out', [])

        cat_name = getattr(self, 'selected_family_filter', FAM_ALL)
        if cat_name not in ('Tout', FAM_ALL, ''):
            cat_clean = cat_name.strip()
            base_list = [p for p in base_list if str(p.get('category', '')).strip() == cat_clean]

        hide_unlimited_modes = (
            'request_stock',
            'transfer',
            'purchase',
            'invoice_purchase',
            'order_purchase',
            'return_purchase',
            'stock_in',
            'stock_out',
            'remote_transfer_out',
            'remote_transfer_in',
            'remote_return_client',
            'remote_return_supplier',
        )
        hide_unlimited = (
            expected_mode in hide_unlimited_modes
            or (self.user_sales_mode == LOC_TRUCK and expected_mode == 'return_sale')
        )
        allowed_autre_modes = (
            'sale', 'invoice_sale', 'proforma', 'order_purchase',
            'return_sale', 'stock_in', 'stock_out',
        )
        is_truck_mode = self.user_sales_mode == LOC_TRUCK
        cart_ids = self._get_cart_product_ids()

        visible_base = []
        for p in base_list:
            if not ServerProtocol.is_default_product(p) and str(p.get('id', '')) in cart_ids:
                continue
            if ServerProtocol.is_default_product(p):
                if expected_mode not in allowed_autre_modes or is_truck_mode:
                    continue
            s_context = FinancialEngine.to_decimal(p.get('stock', 0))
            s_store = FinancialEngine.to_decimal(p.get('stock_store', s_context))
            s_wh = FinancialEngine.to_decimal(p.get('stock_warehouse', 0))
            is_unlim = (
                s_context <= UNLIMITED_STOCK_THRESHOLD
                or s_store <= UNLIMITED_STOCK_THRESHOLD
                or s_wh <= UNLIMITED_STOCK_THRESHOLD
            )
            if hide_unlimited and is_unlim:
                continue
            if expected_mode == 'transfer' and (s_context + s_wh) < 0:
                continue
            visible_base.append(p)

        if not query or not str(query).strip():
            self._apply_search_results(visible_base, search_seq, expected_mode)
            return

        q_clean = str(query).lower().strip()
        if q_clean == 'promo':
            filtered = [p for p in visible_base if p.get('has_promo', False)]
        else:
            tokens = q_clean.split()
            filtered = []
            for p in visible_base:
                name_str = str(p.get('name', '')).lower()
                bc_str = str(p.get('barcode', '')).lower()
                ref_str = str(p.get('ref') or p.get('product_ref') or '').lower()
                desc_str = str(p.get('description', '')).lower()
                if q_clean in bc_str or q_clean in ref_str or q_clean in desc_str:
                    filtered.append(p)
                elif all(tok in name_str for tok in tokens):
                    filtered.append(p)

        self._apply_search_results(filtered, search_seq, expected_mode)

    @mainthread
    def _apply_search_results(self, filtered_items: list, search_seq: int = 0, expected_mode: str = None):
        if search_seq and search_seq != getattr(self, '_search_seq', 0):
            return
        if expected_mode is not None and self.current_mode != expected_mode:
            return
        self.current_product_list_source = filtered_items
        self.load_more_products(reset=True)

    def show_zoomed_image(self, image_source: str, title_text: str = 'Image'):
        if not image_source:
            return
        content = MDBoxLayout(
            orientation='vertical',
            padding=[0, dp(4), 0, 0],
            spacing=dp(10),
            size_hint_y=None,
            height=min(dp(420), Window.height * 0.65),
        )
        img_card = MDCard(
            size_hint=(1, 1),
            radius=[14],
            elevation=0,
            line_color=(0.88, 0.90, 0.94, 1),
            line_width=1,
            padding=dp(4),
        )
        img_card.add_widget(FitImage(source=image_source, radius=[12], size_hint=(1, 1), mipmap=True))
        content.add_widget(img_card)
        content.add_widget(self._ui_card_btn('FERMER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), height=46, on_release=lambda x: self.zoom_dialog.dismiss()))
        self.zoom_dialog = MDDialog(
            title=title_text,
            type='custom',
            content_cls=content,
            size_hint=(0.92, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.zoom_dialog)
        self.zoom_dialog.open()

    def open_family_selector_dialog(self):
        if not self.all_categories:
            self.all_categories = ['Tout']
            self.fetch_categories()
        selectable = [c for c in self.all_categories if c not in ('Tout', FAM_ALL)]
        if not selectable:
            self.notify('Aucune famille disponible (à créer sur PC).', 'info')
            return
        full_list = ['(Aucune)'] + selectable
        cur_fam = getattr(self, 'current_selected_family_raw', '(Aucune)')
        options = [
            {
                'label': self.fix_text(fam),
                'code': fam,
                'icon': 'shape-outline' if fam == '(Aucune)' else 'tag-outline',
                'color': (0.45, 0.48, 0.55, 1),
            }
            for fam in full_list
        ]
        self.family_dialog = self._ui_filter_menu('Choisir une famille', options, cur_fam, self._select_family)

    def _select_family(self, category_name: str):
        self.current_selected_family_raw = category_name
        if hasattr(self, 'btn_select_family'):
            self.btn_select_family.text = self.fix_text(category_name)
            self.btn_select_family.font_name = 'ArabicFont'

    def generate_unique_ean13(self, existing_barcodes: set) -> str:
        while True:
            random_part = str(random.randint(0, 99999999999)).zfill(11)
            base_12 = f'7{random_part}'
            odd_sum = sum(int(base_12[i]) for i in range(1, 12, 2))
            even_sum = sum(int(base_12[i]) for i in range(0, 12, 2))
            check_digit = (10 - (odd_sum * 3 + even_sum) % 10) % 10
            bc = f'{base_12}{check_digit}'
            if bc not in existing_barcodes:
                existing_barcodes.add(bc)
                return bc

    def show_manage_product_dialog(self, product, prefilled_barcode=None):
        if not self.is_server_reachable:
            self._ui_info_dialog(
                title='Hors Ligne',
                message='Modification des produits impossible hors ligne.',
                icon='wifi-off',
                markup=False,
            )
            return
        if product and ServerProtocol.is_default_product(product):
            self.notify('Modification interdite (produit système).', 'error')
            return

        is_edit = product is not None
        val_name = product.get('name', '') if is_edit else ''
        val_barcode = product.get('barcode', '') if is_edit else (prefilled_barcode or '')
        val_reference = product.get('description', '') if is_edit else ''
        val_num_prod = str(product.get('ref') or product.get('product_ref') or '') if is_edit else ''
        if val_num_prod == 'None':
            val_num_prod = ''
        raw_fam = str(product.get('category', '') or '') if is_edit else ''
        val_family = raw_fam if raw_fam and raw_fam.lower() != 'none' else '(Aucune)'
        self.current_selected_family_raw = val_family
        current_image = product.get('image', '') if is_edit else ''

        def _fmt_price(v):
            d = FinancialEngine.to_decimal(v)
            return f'{d:.2f}' if d > 0 else ''

        val_cost = _fmt_price(product.get('purchase_price', 0)) if is_edit else ''
        if is_edit:
            raw_p1 = product.get('original_price')
            if raw_p1 is None or FinancialEngine.to_decimal(raw_p1) == 0:
                raw_p1 = product.get('price', 0)
            val_p1 = _fmt_price(raw_p1)
        else:
            val_p1 = ''
        val_p2 = _fmt_price(product.get('price_semi', 0)) if is_edit else ''
        val_p3 = _fmt_price(product.get('price_wholesale', 0)) if is_edit else ''

        raw_stock = FinancialEngine.to_decimal(product.get('stock', 0)) if is_edit else Decimal('0')
        raw_store = FinancialEngine.to_decimal(product.get('stock_store', raw_stock)) if is_edit else Decimal('0')
        raw_wh = FinancialEngine.to_decimal(product.get('stock_warehouse', 0)) if is_edit else Decimal('0')
        is_unlimited = raw_stock <= UNLIMITED_STOCK_THRESHOLD or raw_store <= UNLIMITED_STOCK_THRESHOLD or raw_wh <= UNLIMITED_STOCK_THRESHOLD
        val_stock = '' if is_unlimited else FinancialEngine.format_qty(raw_stock)
        has_movements = bool(product.get('is_used', False)) if is_edit else False

        wrapper = MDBoxLayout(
            orientation='vertical',
            spacing=dp(10),
            size_hint_y=None,
            height=min(dp(610), Window.height * 0.84),
            padding=[0, dp(2), 0, 0],
        )
        scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
        main_box = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(10), padding=[0, dp(2), dp(2), dp(6)])

        card_info = self._ui_section_card((1, 1, 1, 1), (0.88, 0.90, 0.94, 1), 'package-variant', 'Informations Générales')
        self.field_num = MDTextField(text=val_num_prod, hint_text='N° Produit', size_hint_x=1, icon_right='pound')
        card_info.add_widget(self.field_num)

        box_bar = MDBoxLayout(orientation='horizontal', spacing=dp(8), adaptive_height=True)
        self.field_bar = MDTextField(text=val_barcode, hint_text='Code-Barres', size_hint_x=1, pos_hint={'center_y': 0.5})

        def _scan_into_field(x):
            self.target_scan_field = self.field_bar
            self.open_barcode_scanner(None)

        def _gen_barcode(x):
            existing = {str(p.get('barcode', '')).strip() for p in self.all_products_raw if str(p.get('barcode', '')).strip()}
            self.field_bar.text = self.generate_unique_ean13(existing)

        box_bar.add_widget(self.field_bar)
        box_bar.add_widget(self._ui_icon_pill('barcode-scan', (0.90, 0.95, 1, 1), (0.09, 0.44, 0.84, 1), on_release=_scan_into_field, border_color=(0.76, 0.86, 0.97, 1)))
        box_bar.add_widget(self._ui_icon_pill('refresh', (0.94, 0.95, 0.97, 1), (0.25, 0.30, 0.38, 1), on_release=_gen_barcode, border_color=(0.86, 0.88, 0.93, 1)))
        card_info.add_widget(box_bar)

        self.field_name = SmartTextField(text=val_name, hint_text='Désignation *', required=True, icon_right='tag-text-outline')
        self.field_reference = SmartTextField(text=val_reference, hint_text='Référence (Description)', icon_right='text')
        card_info.add_widget(self.field_name)
        card_info.add_widget(self.field_reference)

        card_info.add_widget(MDLabel(text='Famille :', font_style='Caption', bold=True, theme_text_color='Secondary', size_hint_y=None, height=dp(16)))
        fam_card = MDCard(
            size_hint=(1, None),
            height=dp(46),
            radius=[12],
            md_bg_color=(0.95, 0.96, 0.98, 1),
            line_color=(0.86, 0.88, 0.93, 1),
            line_width=1,
            elevation=0,
            ripple_behavior=True,
            on_release=lambda x: self.open_family_selector_dialog(),
        )
        fam_inner = MDBoxLayout(orientation='horizontal', padding=[dp(12), 0, dp(10), 0], spacing=dp(8))
        fam_inner.add_widget(MDIcon(icon='shape-outline', theme_text_color='Primary', font_size='19sp', size_hint_x=None, width=dp(22), pos_hint={'center_y': 0.5}))
        self.btn_select_family = MDLabel(
            text=self.fix_text(val_family),
            font_name='ArabicFont',
            theme_text_color='Custom',
            text_color=(0.15, 0.17, 0.22, 1),
            font_style='Subtitle2',
            bold=True,
            halign='left',
            valign='center',
            shorten=True,
            shorten_from='right',
        )
        fam_inner.add_widget(self.btn_select_family)
        fam_inner.add_widget(MDIcon(icon='chevron-down', theme_text_color='Secondary', size_hint_x=None, width=dp(20), pos_hint={'center_y': 0.5}))
        fam_card.add_widget(fam_inner)
        card_info.add_widget(fam_card)

        img_status = 'Image disponible (PC)' if current_image else 'Aucune image'
        img_color = (0.04, 0.58, 0.22, 1) if current_image else (0.45, 0.48, 0.54, 1)
        box_img = MDCard(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(44),
            radius=[12],
            elevation=0,
            md_bg_color=(0.96, 0.97, 0.99, 1),
            line_color=(0.88, 0.90, 0.94, 1),
            line_width=1,
            padding=[dp(12), 0],
            spacing=dp(8),
        )
        box_img.add_widget(MDIcon(icon='image-outline', theme_text_color='Custom', text_color=img_color, font_size='20sp', size_hint_x=None, width=dp(22), pos_hint={'center_y': 0.5}))
        box_img.add_widget(MDLabel(text=img_status, font_style='Caption', bold=True, theme_text_color='Custom', text_color=img_color, valign='middle', pos_hint={'center_y': 0.5}))
        card_info.add_widget(box_img)
        main_box.add_widget(card_info)

        self.chk_unlimited = None
        self.field_stock = None
        self.field_cost = None
        if not has_movements:
            card_stock = self._ui_section_card((0.96, 0.98, 1, 1), (0.82, 0.89, 0.97, 1), 'warehouse', 'Stock Initial', icon_color=(0.09, 0.44, 0.84, 1))
            row_stock = MDBoxLayout(orientation='horizontal', spacing=dp(10), adaptive_height=True)
            unlim_card = MDCard(
                orientation='horizontal',
                size_hint_x=0.46,
                size_hint_y=None,
                height=dp(48),
                radius=[10],
                elevation=0,
                md_bg_color=(1, 1, 1, 1),
                line_color=(0.84, 0.89, 0.96, 1),
                line_width=1,
                padding=[dp(4), 0, dp(8), 0],
                spacing=dp(2),
                pos_hint={'center_y': 0.5},
                ripple_behavior=True,
            )
            self.chk_unlimited = MDCheckbox(active=is_unlimited, size_hint=(None, None), size=(dp(38), dp(38)), pos_hint={'center_y': 0.5})
            unlim_card.bind(on_release=lambda *a: setattr(self.chk_unlimited, 'active', not self.chk_unlimited.active))
            unlim_card.add_widget(self.chk_unlimited)
            unlim_card.add_widget(MDLabel(text='Illimité', font_style='Subtitle2', bold=True, theme_text_color='Primary', valign='middle', pos_hint={'center_y': 0.5}))
            self.field_stock = MDTextField(text=val_stock, hint_text='Quantité', input_filter='float', size_hint_x=0.54, pos_hint={'center_y': 0.5})
            self.chk_unlimited.bind(active=lambda chk, val: setattr(self.field_stock, 'disabled', bool(val)))
            self.field_stock.disabled = is_unlimited
            row_stock.add_widget(unlim_card)
            row_stock.add_widget(self.field_stock)
            card_stock.add_widget(row_stock)
            main_box.add_widget(card_stock)

            card_cost = self._ui_section_card((1, 0.96, 0.96, 1), (0.94, 0.80, 0.80, 1), 'cash-minus', "Prix d'Achat (Coût)", icon_color=(0.82, 0.16, 0.16, 1))
            self.field_cost = MDTextField(text=val_cost, hint_text="Prix d'achat (DA)", input_filter='float', text_color_normal=(0.82, 0.1, 0.1, 1), text_color_focus=(0.82, 0.1, 0.1, 1))
            card_cost.add_widget(self.field_cost)
            main_box.add_widget(card_cost)

        card_selling = self._ui_section_card((0.95, 0.99, 0.96, 1), (0.74, 0.89, 0.79, 1), 'cash-plus', 'Prix de Vente', icon_color=(0.04, 0.58, 0.22, 1))
        self.field_p1 = MDTextField(text=val_p1, hint_text='Prix Détail (Client)', input_filter='float', text_color_normal=(0, 0.52, 0.15, 1), text_color_focus=(0, 0.65, 0.2, 1))
        card_selling.add_widget(self.field_p1)
        row_p23 = MDBoxLayout(orientation='horizontal', spacing=dp(10), adaptive_height=True)
        self.field_p2 = MDTextField(text=val_p2, hint_text='Prix Demi-Gros', input_filter='float', size_hint_x=0.5, text_color_normal=(0, 0.52, 0.15, 1), text_color_focus=(0, 0.65, 0.2, 1))
        self.field_p3 = MDTextField(text=val_p3, hint_text='Prix Gros', input_filter='float', size_hint_x=0.5, text_color_normal=(0, 0.52, 0.15, 1), text_color_focus=(0, 0.65, 0.2, 1))
        row_p23.add_widget(self.field_p2)
        row_p23.add_widget(self.field_p3)
        card_selling.add_widget(row_p23)
        main_box.add_widget(card_selling)

        scroll.add_widget(main_box)
        wrapper.add_widget(scroll)

        def _save_product(x):
            name_val = self.field_name.get_value().strip()
            if not name_val:
                self.field_name.error = True
                self.notify('La désignation est obligatoire.', 'error')
                return

            def _dec_field(tf) -> Decimal:
                if not tf or not tf.text:
                    return Decimal('0')
                return FinancialEngine.to_decimal(tf.text)

            p1 = _dec_field(self.field_p1)
            p2 = _dec_field(self.field_p2)
            p3 = _dec_field(self.field_p3)
            if has_movements:
                stock_val = raw_stock
                cost_val = FinancialEngine.to_decimal(product.get('purchase_price', 0))
            else:
                stock_val = Decimal(str(UNLIMITED_STOCK_VALUE)) if (self.chk_unlimited and self.chk_unlimited.active) else _dec_field(self.field_stock)
                cost_val = _dec_field(self.field_cost)

            if any(v < 0 or v >= MAX_AMOUNT_LIMIT for v in (p1, p2, p3, cost_val)):
                self.show_server_error_dialog('Montant invalide', 'Les prix doivent être positifs et inférieurs aux limites autorisées.')
                return
            if not has_movements:
                if stock_val > UNLIMITED_STOCK_THRESHOLD and (stock_val < 0 or stock_val > MAX_QTY_LIMIT):
                    self.show_server_error_dialog('Quantité invalide', 'La quantité en stock est hors limites autorisées.')
                    return
                if stock_val > 0 and (stock_val * cost_val) >= MAX_AMOUNT_LIMIT:
                    self.show_server_error_dialog('Valeur stock invalide', 'La valeur initiale du stock dépasse la limite autorisée.')
                    return

            fam_val = getattr(self, 'current_selected_family_raw', '')
            if fam_val in ('(Aucune)', 'Tout', FAM_ALL):
                fam_val = ''

            payload = {
                'action': 'update' if is_edit else 'add',
                'id': product['id'] if is_edit else None,
                'name': name_val,
                'barcode': self.field_bar.text.strip(),
                'description': self.field_reference.get_value().strip(),
                'product_ref': self.field_num.text.strip(),
                'category': fam_val,
                'stock': float(stock_val),
                'cost': float(FinancialEngine.quantize_money(cost_val)),
                'price': float(FinancialEngine.quantize_money(p1)),
                'price_semi': float(FinancialEngine.quantize_money(p2)),
                'price_wholesale': float(FinancialEngine.quantize_money(p3)),
                'image_path': current_image,
                'user_name': self.current_user_name,
                'unit': product.get('unit', '') if is_edit else '',
                'tva': float(FinancialEngine.to_decimal(product.get('tva', 0))) if is_edit else 0.0,
            }
            endpoint = '/api/update_product' if is_edit else '/api/add_product'

            def _on_ok(req, res):
                if isinstance(res, dict) and res.get('status') == 'error':
                    self.show_server_error_dialog('Refus du serveur', ServerProtocol.translate_server_error_fr(res.get('message', '')))
                    return
                if getattr(self, 'dialog', None):
                    self.dialog.dismiss()
                self.fetch_products()
                self.notify('Produit enregistré avec succès', 'success')

            def _on_fail(req, err):
                is_biz, msg = ApiClient.extract_error_message(req, err)
                if is_biz:
                    self.show_server_error_dialog('Refus du serveur', msg)
                else:
                    self.notify(msg, 'error')

            UrlRequest(
                f'{self.api_base}{endpoint}',
                req_body=json.dumps(payload),
                method='POST',
                on_success=_on_ok,
                on_failure=_on_fail,
                on_error=_on_fail,
            )

        def _delete_product(x):
            if not is_edit:
                return
            if has_movements:
                self.show_server_error_dialog(
                    'Suppression interdite',
                    "Ce produit a déjà été utilisé dans des opérations.\nIl est impossible de le supprimer pour préserver l'historique.",
                )
                return

            def _confirm_del():
                def _on_del_ok(r, s):
                    if isinstance(s, dict) and s.get('status') == 'error':
                        self.show_server_error_dialog('Suppression refusée', ServerProtocol.translate_server_error_fr(s.get('message', '')))
                        return
                    if getattr(self, 'dialog', None):
                        self.dialog.dismiss()
                    self.fetch_products()
                    self.notify('Produit supprimé', 'success')

                def _on_del_fail(r, e):
                    _, msg = ApiClient.extract_error_message(r, e)
                    self.show_server_error_dialog('Suppression refusée', msg)

                UrlRequest(
                    f'{self.api_base}/api/delete_product',
                    req_body=json.dumps({'id': product['id']}),
                    method='POST',
                    on_success=_on_del_ok,
                    on_failure=_on_del_fail,
                    on_error=_on_del_fail,
                )

            self.del_confirm_dialog = self._ui_confirm_dialog(
                title='Confirmation de suppression',
                message='Voulez-vous vraiment supprimer ce produit ?',
                confirm_text='OUI, SUPPRIMER',
                cancel_text='NON',
                icon='trash-can-outline',
                confirm_icon='trash-can-outline',
                on_confirm=_confirm_del,
            )

        btns = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint=(1, None), height=dp(48))
        btns.add_widget(
            self._ui_card_btn(
                'FERMER',
                (0.92, 0.93, 0.95, 1),
                text_color=(0.35, 0.35, 0.4, 1),
                size_hint_x=0.30 if is_edit else 0.35,
                on_release=lambda x: self.dialog.dismiss(),
            )
        )
        if is_edit:
            btns.add_widget(
                self._ui_icon_pill(
                    'trash-can-outline',
                    (1, 0.92, 0.92, 1),
                    (0.82, 0.12, 0.12, 1),
                    on_release=_delete_product,
                    border_color=(0.94, 0.74, 0.74, 1),
                    size_dp=48,
                    radius=12,
                )
            )
        btns.add_widget(
            self._ui_card_btn(
                'ENREGISTRER',
                (0.0, 0.62, 0.25, 1),
                icon='check-circle-outline',
                size_hint_x=0.70 if is_edit else 0.65,
                elevation=1,
                on_release=_save_product,
            )
        )
        wrapper.add_widget(btns)

        self.dialog = MDDialog(
            title='Fiche Produit' if is_edit else 'Nouveau Produit',
            type='custom',
            content_cls=wrapper,
            buttons=[],
            size_hint=(0.96, None),
            radius=[18, 18, 18, 18],
        )
        self._fit_dialog(self.dialog)
        self.dialog.open()
        if not is_edit:
            Clock.schedule_once(lambda x: setattr(self.field_name, 'focus', True), 0.4)

    def _is_negative_stock_enforced(self) -> bool:
        mode = self.current_mode
        if mode == 'transfer':
            return True
        if self.allow_negative_stock:
            return False
        if mode in ('sale', 'invoice_sale', 'return_purchase', 'stock_out', 'remote_transfer_out', 'remote_return_supplier'):
            return True
        return False

    def _find_product_stock_data(self, prod_id, fallback_item=None):
        pid_str = str(prod_id)
        for source_list in (self.all_products_raw, getattr(self, 'remote_filtered_products_out', [])):
            for p in source_list or []:
                if str(p.get('id', '')) == pid_str:
                    return p
        if self.cache_store and self.cache_store.exists('products'):
            for p in self._unwrap_product_list(self.cache_store.get('products').get('data', [])):
                if str(p.get('id', '')) == pid_str:
                    return p
        if fallback_item and ('stock_store' in fallback_item or 'stock' in fallback_item):
            return fallback_item
        return fallback_item

    def _check_stock_availability(
        self,
        product: dict,
        qty_to_add,
        strict_location: bool = False,
        exclude_cart_item=None,
        check_already_total: bool = False,
        override_orig_qty=None,
    ) -> dict:
        if not self._is_negative_stock_enforced():
            return {'allowed': True}
        if ServerProtocol.is_default_product(product):
            return {'allowed': True}

        prod_id_str = str(product.get('id', ''))
        s_context = FinancialEngine.to_decimal(product.get('stock', 0))
        s_store = FinancialEngine.to_decimal(product.get('stock_store', s_context))
        s_wh = FinancialEngine.to_decimal(product.get('stock_warehouse', 0))

        if self.user_sales_mode == LOC_TRUCK and self.current_mode != 'transfer':
            if s_context <= UNLIMITED_STOCK_THRESHOLD:
                return {'allowed': True}
            available = s_context
            location_label = 'VAN'
            depot_qty = None
        else:
            if s_store <= UNLIMITED_STOCK_THRESHOLD or s_wh <= UNLIMITED_STOCK_THRESHOLD:
                return {'allowed': True}
            if self.current_mode in ('stock_out', 'remote_transfer_out', 'remote_return_supplier'):
                available = s_store
                location_label = 'Magasin'
                depot_qty = None
            elif strict_location or self.sm.current == 'cart':
                if self.selected_location == LOC_WAREHOUSE:
                    available = s_wh
                    location_label = 'Dépôt'
                    depot_qty = s_store if s_store > 0 else None
                else:
                    available = s_store
                    location_label = 'Magasin'
                    depot_qty = s_wh if s_wh > 0 else None
            else:
                if self.selected_location == LOC_WAREHOUSE:
                    available = s_wh
                    location_label = 'Dépôt'
                    depot_qty = s_store if s_store > 0 else None
                else:
                    available = max(s_store, s_wh) if s_wh > 0 else s_store
                    location_label = 'Magasin / Dépôt' if s_wh > 0 else 'Magasin'
                    depot_qty = None

        if check_already_total:
            in_cart_qty = Decimal('0')
            orig_server_qty = FinancialEngine.to_decimal(override_orig_qty or 0)
        else:
            in_cart_qty = Decimal('0')
            orig_server_qty = Decimal('0')
            for c_item in self.cart:
                if exclude_cart_item is not None and c_item is exclude_cart_item:
                    continue
                if str(c_item.get('id', '')) == prod_id_str:
                    in_cart_qty += FinancialEngine.to_decimal(c_item.get('qty', 0))
                    orig_server_qty += FinancialEngine.to_decimal(c_item.get('original_server_qty', 0))
            if exclude_cart_item is not None:
                orig_server_qty += FinancialEngine.to_decimal(exclude_cart_item.get('original_server_qty', 0))

        requested_total = in_cart_qty + FinancialEngine.to_decimal(qty_to_add)
        net_required = requested_total - orig_server_qty
        effective_available = available + orig_server_qty
        if net_required > available:
            return {
                'allowed': False,
                'available': effective_available,
                'requested': requested_total,
                'location_label': location_label,
                'depot_qty': depot_qty,
            }
        return {'allowed': True}

    def show_stock_insufficient_dialog(self, product_name, available_qty, requested_qty, location_label=None, depot_qty=None, use_alert_lock=False):
        if use_alert_lock and self.is_showing_alert:
            return
        if use_alert_lock:
            self.is_showing_alert = True

        clean_name = self.fix_text(str(product_name or 'Article'))
        avail_str = FinancialEngine.format_qty(available_qty)
        req_str = FinancialEngine.format_qty(requested_qty)
        is_transfer = self.current_mode == 'transfer'

        if getattr(self, 'stock_error_dialog', None):
            try:
                self.stock_error_dialog.dismiss()
            except Exception:
                pass

        content = MDBoxLayout(
            orientation='vertical',
            size_hint_y=None,
            adaptive_height=True,
            spacing=dp(12),
            padding=[0, 0, 0, dp(2)],
        )
        badge = self._ui_icon_pill('package-variant-closed-remove', (1, 0.92, 0.92, 1), (0.82, 0.12, 0.12, 1), size_dp=56, radius=28, icon_size='28sp')
        badge.pos_hint = {'center_x': 0.5}
        content.add_widget(badge)

        content.add_widget(MDLabel(text='Transfert Bloqué' if is_transfer else 'Stock Insuffisant', halign='center', font_style='H6', bold=True, theme_text_color='Custom', text_color=(0.78, 0.12, 0.12, 1), size_hint_y=None, height=dp(28)))

        if is_transfer:
            msg = f"Quantité demandée supérieure au stock disponible pour :\n[b]{clean_name}[/b]"
            if location_label == 'Magasin' and depot_qty is not None and depot_qty > 0:
                msg += f'\n\n(Note : {FinancialEngine.format_qty(depot_qty)} disponible(s) au Dépôt. Inversez le sens.)'
            elif location_label == 'Dépôt' and depot_qty is not None and depot_qty > 0:
                msg += f'\n\n(Note : {FinancialEngine.format_qty(depot_qty)} disponible(s) au Magasin. Inversez le sens.)'
        else:
            msg = f"Stock insuffisant ({location_label or 'Magasin'}) pour :\n[b]{clean_name}[/b]\n\nLa vente avec stock négatif est désactivée sur le serveur."
            if location_label == 'Magasin' and depot_qty is not None and depot_qty > 0:
                msg += f"\n\n(Note : {FinancialEngine.format_qty(depot_qty)} disponible(s) au Dépôt. Changez l'emplacement dans le panier.)"
            elif location_label == 'Dépôt' and depot_qty is not None and depot_qty > 0:
                msg += f"\n\n(Note : {FinancialEngine.format_qty(depot_qty)} disponible(s) au Magasin. Changez l'emplacement dans le panier.)"

        msg_card = MDCard(orientation='vertical', size_hint=(1, None), adaptive_height=True, radius=[12], elevation=0, md_bg_color=(1, 0.95, 0.95, 1), line_color=(0.94, 0.78, 0.78, 1), line_width=1, padding=[dp(14), dp(10)])
        msg_card.add_widget(self._ui_wrap_label(msg, font_style='Body2', halign='center', bold=True, theme_color='Custom', text_color=(0.25, 0.14, 0.14, 1), min_h=22, markup=True))
        content.add_widget(msg_card)

        kpi_row = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint=(1, None), height=dp(62))
        c_avail = MDCard(orientation='vertical', size_hint_x=0.5, radius=[12], elevation=0, md_bg_color=(0.96, 0.97, 0.99, 1), line_color=(0.86, 0.88, 0.93, 1), line_width=1, padding=[dp(8), dp(6)], spacing=dp(2))
        c_avail.add_widget(MDLabel(text='DISPONIBLE', halign='center', font_style='Caption', bold=True, theme_text_color='Secondary', size_hint_y=None, height=dp(16)))
        c_avail.add_widget(MDLabel(text=avail_str, halign='center', valign='middle', font_style='H6', bold=True, theme_text_color='Custom', text_color=(0.82, 0.12, 0.12, 1)))

        c_req = MDCard(orientation='vertical', size_hint_x=0.5, radius=[12], elevation=0, md_bg_color=(1, 0.96, 0.90, 1), line_color=(0.94, 0.80, 0.62, 1), line_width=1, padding=[dp(8), dp(6)], spacing=dp(2))
        c_req.add_widget(MDLabel(text='DEMANDÉ', halign='center', font_style='Caption', bold=True, theme_text_color='Custom', text_color=(0.75, 0.38, 0, 1), size_hint_y=None, height=dp(16)))
        c_req.add_widget(MDLabel(text=req_str, halign='center', valign='middle', font_style='H6', bold=True, theme_text_color='Custom', text_color=(0.85, 0.42, 0, 1)))
        kpi_row.add_widget(c_avail)
        kpi_row.add_widget(c_req)
        content.add_widget(kpi_row)

        def _close_dlg(*args):
            if getattr(self, 'stock_error_dialog', None):
                self.stock_error_dialog.dismiss()
                self.stock_error_dialog = None
            if use_alert_lock:
                self.is_showing_alert = False

        content.add_widget(self._ui_card_btn('COMPRIS', (0.82, 0.12, 0.12, 1), icon='check-circle-outline', font_size='15sp', elevation=1, on_release=_close_dlg))

        self.stock_error_dialog = MDDialog(
            title='',
            type='custom',
            content_cls=content,
            buttons=[],
            size_hint=(0.90, None),
            radius=[20, 20, 20, 20],
        )
        self.stock_error_dialog.bind(on_dismiss=lambda *a: setattr(self, 'is_showing_alert', False) if use_alert_lock else None)
        self.stock_error_dialog.open()

    def _resolve_unit_price(self, product: dict, mode: str) -> Decimal:
        is_sale_ctx = mode in ('sale', 'return_sale', 'invoice_sale', 'proforma')
        if not is_sale_ctx:
            raw_p = product.get('purchase_price')
            if raw_p is None:
                raw_p = product.get('price', 0)
            return FinancialEngine.quantize_money(raw_p)

        if product.get('has_promo', False):
            return FinancialEngine.quantize_money(product.get('price', 0))

        cat = ServerProtocol.to_ui_price_category(self.selected_entity.get('category', '') if self.selected_entity else '')
        if cat == 'Gros':
            val = FinancialEngine.to_decimal(product.get('price_wholesale', 0))
        elif cat == 'Demi-Gros':
            val = FinancialEngine.to_decimal(product.get('price_semi', 0))
        else:
            val = Decimal('0')

        if val <= Decimal('0'):
            val = FinancialEngine.to_decimal(product.get('price', 0))
        return FinancialEngine.quantize_money(val)

    def _find_product_full_data(self, prod_id, fallback_item=None):
        pid_str = str(prod_id)
        for source_list in (self.all_products_raw, self.all_products_truck, getattr(self, 'remote_filtered_products_out', [])):
            for p in source_list or []:
                if str(p.get('id', '')) == pid_str:
                    return p
        if self.cache_store and self.cache_store.exists('products'):
            for p in self._unwrap_product_list(self.cache_store.get('products').get('data', [])):
                if str(p.get('id', '')) == pid_str:
                    return p
        return fallback_item

    def _compute_special_pricing_breakdown(self, product: dict, total_qty: Decimal, normal_price: Decimal) -> tuple:
        if not product or product.get('has_promo', False):
            return False, Decimal('0'), normal_price, total_qty
        special_prices = product.get('special_prices') or []
        if not special_prices or total_qty <= Decimal('0'):
            return False, Decimal('0'), normal_price, total_qty

        sorted_tiers = sorted(
            special_prices,
            key=lambda t: FinancialEngine.to_decimal(t.get('quantity_threshold', 0)),
            reverse=True,
        )
        for tier in sorted_tiers:
            threshold = FinancialEngine.to_decimal(tier.get('quantity_threshold', 0))
            if threshold <= Decimal('0'):
                continue
            if total_qty >= threshold:
                packs = int(total_qty // threshold)
                if packs >= 1:
                    qty_special = (Decimal(str(packs)) * threshold).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)
                    qty_normal = (total_qty - qty_special).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)
                    tier_price = FinancialEngine.to_decimal(tier.get('price', 0))
                    if str(tier.get('price_type', 'UNIT')).strip().upper() == 'TOTAL':
                        price_special_unit = (tier_price / threshold).quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP)
                    else:
                        price_special_unit = FinancialEngine.quantize_money(tier_price)
                    return True, qty_special, price_special_unit, qty_normal
        return False, Decimal('0'), normal_price, total_qty

    def _recalculate_and_apply_special_pricing(self, product_id):
        if ServerProtocol.is_default_product({'id': product_id}):
            return
        if self.current_mode not in ('sale', 'return_sale', 'invoice_sale', 'proforma'):
            return

        pid_str = str(product_id)
        auto_indices = [
            idx for idx, it in enumerate(self.cart)
            if str(it.get('id', '')) == pid_str and not it.get('is_user_edited_price', False)
        ]
        if not auto_indices:
            return

        first_item = self.cart[auto_indices[0]]
        prod_data = self._find_product_full_data(product_id, fallback_item=first_item)
        if not prod_data:
            return

        total_qty = sum(
            (FinancialEngine.to_decimal(self.cart[i].get('qty', 0)) for i in auto_indices),
            Decimal('0'),
        )
        if total_qty <= Decimal('0'):
            return

        normal_price = self._resolve_unit_price(prod_data, self.current_mode)
        found_special, qty_special, price_special_unit, qty_normal = self._compute_special_pricing_breakdown(
            prod_data, total_qty, normal_price
        )

        total_orig_srv_qty = sum(
            (FinancialEngine.to_decimal(self.cart[i].get('original_server_qty', 0)) for i in auto_indices),
            Decimal('0'),
        )

        template = dict(first_item)
        template['special_prices'] = list(prod_data.get('special_prices') or template.get('special_prices') or [])
        if 'price_semi' in prod_data:
            template['price_semi'] = prod_data.get('price_semi', 0)
        if 'price_wholesale' in prod_data:
            template['price_wholesale'] = prod_data.get('price_wholesale', 0)
        if 'has_promo' in prod_data:
            template['has_promo'] = bool(prod_data.get('has_promo', False))
        if 'original_price' in prod_data:
            template['original_price'] = float(FinancialEngine.to_decimal(prod_data.get('original_price', normal_price)))

        replacement_lines = []
        if found_special and qty_special > Decimal('0'):
            sp_line = dict(template)
            sp_line['price'] = float(price_special_unit)
            sp_line['qty'] = float(qty_special)
            sp_line['is_special_price'] = True
            sp_line['is_user_edited_price'] = False
            sp_line['original_unit_price'] = float(price_special_unit)
            if total_orig_srv_qty > Decimal('0'):
                sp_line['original_server_qty'] = float(total_orig_srv_qty)
                total_orig_srv_qty = Decimal('0')
            else:
                sp_line.pop('original_server_qty', None)
            replacement_lines.append(sp_line)

        if qty_normal > Decimal('0'):
            nm_line = dict(template)
            nm_line['price'] = float(normal_price)
            nm_line['qty'] = float(qty_normal)
            nm_line['is_special_price'] = False
            nm_line['is_user_edited_price'] = False
            nm_line['original_unit_price'] = float(normal_price)
            if total_orig_srv_qty > Decimal('0'):
                nm_line['original_server_qty'] = float(total_orig_srv_qty)
            else:
                nm_line.pop('original_server_qty', None)
            replacement_lines.append(nm_line)

        first_pos = auto_indices[0]
        auto_set = set(auto_indices)
        new_cart = []
        inserted = False
        for idx, it in enumerate(self.cart):
            if idx in auto_set:
                if idx == first_pos and not inserted:
                    new_cart.extend(replacement_lines)
                    inserted = True
            else:
                new_cart.append(it)
        self.cart = new_cart

    def open_add_to_cart_dialog(self, product: dict, mode: str):
        if mode in ('remote_transfer_out', 'remote_transfer_in', 'remote_return_client', 'remote_return_supplier'):
            if not getattr(self, 'is_remote_live_data', False):
                self.play_sound('error')
                self.notify('Action bloquée : attente de la synchronisation en direct.', 'error')
                return
        if mode == 'manage_products':
            self.show_manage_product_dialog(product)
            return

        stock_check = self._check_stock_availability(product, Decimal('0.0001'))
        if not stock_check['allowed']:
            self.play_sound('error')
            self.show_stock_insufficient_dialog(
                product.get('name', 'Article'),
                stock_check['available'],
                1,
                location_label=stock_check.get('location_label'),
                depot_qty=stock_check.get('depot_qty'),
            )
            return

        hide_price_ui = mode in ('transfer', 'request_stock', 'stock_in', 'stock_out', 'order_purchase')
        is_sale_ctx = mode in ('sale', 'return_sale', 'invoice_sale', 'proforma')
        is_virtual = ServerProtocol.is_default_product(product)
        curr_price = self._resolve_unit_price(product, mode)
        price_val_str = FinancialEngine.format_qty(curr_price)

        self.active_input_target = 'qty'
        self.input_reset_mode = True
        self.price_manually_edited_in_dialog = False

        def _upd_colors():
            act_bg, act_border = (0.93, 0.99, 0.95, 1), (0.05, 0.62, 0.28, 1)
            inact_bg, inact_border = (0.96, 0.97, 0.98, 1), (0.86, 0.88, 0.93, 1)
            for attr, key in (('qty_card', 'qty'), ('price_card', 'price'), ('add_name_card', 'name')):
                card = getattr(self, attr, None)
                if card:
                    is_act = self.active_input_target == key
                    card.md_bg_color = act_bg if is_act else inact_bg
                    card.line_color = act_border if is_act else inact_border
                    card.line_width = 1.4 if is_act else 1.0

        header_box = MDBoxLayout(orientation='vertical', size_hint_y=None, adaptive_height=True, spacing=dp(4))
        lbl_title = self._ui_wrap_label(
            self.fix_text(product.get('name')),
            font_style='Subtitle1',
            halign='center',
            bold=True,
            theme_color='Primary',
            min_h=22,
        )
        lbl_title.font_size = '16sp'
        lbl_title.max_lines = 2
        header_box.add_widget(lbl_title)

        if is_sale_ctx and product.get('has_promo', False):
            header_box.add_widget(MDLabel(text='PROMOTION ACTIVÉE', halign='center', theme_text_color='Custom', text_color=(0.85, 0.1, 0.1, 1), font_style='Caption', bold=True, size_hint_y=None, height=dp(18)))
        elif is_sale_ctx and product.get('special_prices'):
            sp_list = sorted(
                product.get('special_prices') or [],
                key=lambda t: FinancialEngine.to_decimal(t.get('quantity_threshold', 0)),
            )
            sp_hints = []
            for t in sp_list[:2]:
                th = FinancialEngine.format_qty(t.get('quantity_threshold', 0))
                pr = FinancialEngine.format_money(t.get('price', 0))
                kind = 'Lot' if str(t.get('price_type', 'UNIT')).upper() == 'TOTAL' else 'Unité'
                sp_hints.append(f'{th}+ = {pr} ({kind})')
            if sp_hints:
                header_box.add_widget(MDLabel(text='Tarif spécial : ' + ' | '.join(sp_hints), halign='center', theme_text_color='Custom', text_color=(0.05, 0.48, 0.42, 1), font_style='Caption', bold=True, size_hint_y=None, height=dp(18)))

        base_h = 430 if hide_price_ui else 510
        if is_virtual:
            base_h += 70
        target_h = min(dp(base_h), Window.height * 0.86)
        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, height=target_h, padding=[0, 0, 0, dp(2)])
        content.add_widget(header_box)

        if is_virtual:
            cnt = sum(1 for item in self.cart if str(item.get('name', '')).startswith('Autre Article'))
            default_virt_name = f'Autre Article {cnt + 1}'
            self.add_name_card = MDCard(size_hint=(1, None), height=dp(58), radius=[12], elevation=0, padding=[dp(12), dp(4)], line_width=1)
            self.add_name_field = SmartTextField(
                text='',
                hint_text=f'Désignation (par défaut : {default_virt_name})',
                font_size='16sp',
                halign='center',
                mode='line',
                line_color_normal=(0, 0, 0, 0),
                line_color_focus=(0, 0, 0, 0),
                pos_hint={'center_y': 0.5},
            )
            self.add_name_field.bind(on_touch_down=lambda i, t: (setattr(self, 'active_input_target', 'name'), _upd_colors(), False)[2] if i.collide_point(*t.pos) else False)
            self.add_name_card.add_widget(self.add_name_field)
            content.add_widget(self.add_name_card)
        else:
            for attr in ('add_name_field', 'add_name_card'):
                if hasattr(self, attr):
                    delattr(self, attr)

        if not hide_price_ui:
            def _select_price(*args):
                if self.active_input_target != 'price':
                    self.input_reset_mode = True
                self.active_input_target = 'price'
                _upd_colors()

            self.price_card = MDCard(
                orientation='vertical',
                size_hint=(1, None),
                height=dp(64),
                radius=[12],
                elevation=0,
                padding=[dp(12), dp(6)],
                spacing=dp(2),
                ripple_behavior=True,
                on_release=_select_price,
            )
            self.price_card.add_widget(MDLabel(text='Prix Unitaire (DA)', font_style='Caption', bold=True, halign='center', theme_text_color='Secondary', size_hint_y=None, height=dp(16)))
            self.price_field = MDLabel(text=price_val_str, font_size='24sp', bold=True, halign='center', valign='middle', theme_text_color='Custom', text_color=(0.1, 0.12, 0.16, 1))
            self.price_card.add_widget(self.price_field)
            content.add_widget(self.price_card)
        else:
            for attr in ('price_field', 'price_card'):
                if hasattr(self, attr):
                    delattr(self, attr)

        def _select_qty(*args):
            if self.active_input_target != 'qty':
                self.input_reset_mode = True
            self.active_input_target = 'qty'
            _upd_colors()

        qty_row = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint_y=None, height=dp(58))
        btn_minus = self._ui_icon_pill('minus', (1, 0.93, 0.93, 1), (0.82, 0.12, 0.12, 1), size_dp=56, radius=12, icon_size='24sp', border_color=(0.94, 0.74, 0.74, 1), clickable=True)
        btn_minus.height = dp(58)

        self.qty_card = MDCard(
            orientation='vertical',
            size_hint_x=1,
            size_hint_y=None,
            height=dp(58),
            radius=[12],
            elevation=0,
            padding=[dp(10), dp(4)],
            spacing=dp(1),
            ripple_behavior=True,
            on_release=_select_qty,
        )
        self.qty_card.add_widget(MDLabel(text='Quantité', font_style='Caption', bold=True, halign='center', theme_text_color='Secondary', size_hint_y=None, height=dp(15)))
        self.qty_field = MDLabel(text='1', font_size='25sp', bold=True, halign='center', valign='middle', theme_text_color='Custom', text_color=(0.1, 0.12, 0.16, 1))
        self.qty_card.add_widget(self.qty_field)

        btn_plus = self._ui_icon_pill('plus', (0.90, 0.98, 0.92, 1), (0.04, 0.58, 0.22, 1), size_dp=56, radius=12, icon_size='24sp', border_color=(0.68, 0.88, 0.74, 1), clickable=True)
        btn_plus.height = dp(58)

        qty_row.add_widget(btn_minus)
        qty_row.add_widget(self.qty_card)
        qty_row.add_widget(btn_plus)
        content.add_widget(qty_row)

        self.btn_add = MDCard(
            orientation='vertical',
            size_hint_x=0.65,
            size_hint_y=None,
            height=dp(52),
            radius=[12],
            elevation=1,
            md_bg_color=(0.04, 0.62, 0.25, 1),
            ripple_behavior=True,
            padding=[dp(8), dp(4)],
            spacing=dp(1),
        )
        lbl_add_main = MDLabel(text='AJOUTER', bold=True, font_size='14.5sp', halign='center', valign='middle', theme_text_color='Custom', text_color=(1, 1, 1, 1))
        lbl_add_sub = MDLabel(text='', bold=True, font_size='13sp', halign='center', valign='middle', theme_text_color='Custom', text_color=(1, 1, 1, 0.92), size_hint_y=None, height=0, opacity=0)
        self.btn_add.add_widget(lbl_add_main)
        self.btn_add.add_widget(lbl_add_sub)

        temp_product = product.copy()
        if is_sale_ctx:
            temp_product['price'] = float(curr_price)

        def _update_btn_text():
            if hide_price_ui:
                lbl_add_main.text = 'AJOUTER'
                lbl_add_sub.text = ''
                lbl_add_sub.height = 0
                lbl_add_sub.opacity = 0
                return
            q = FinancialEngine.to_decimal(self.qty_field.text or '0')
            p = FinancialEngine.to_decimal(self.price_field.text or '0')
            if is_sale_ctx and not self.price_manually_edited_in_dialog:
                found_sp, q_sp, p_sp, q_nm = self._compute_special_pricing_breakdown(product, q, curr_price)
                if found_sp:
                    preview_total = FinancialEngine.quantize_money(q_sp * p_sp) + FinancialEngine.quantize_money(q_nm * curr_price)
                    lbl_add_main.text = 'AJOUTER (Spécial)'
                    lbl_add_sub.text = FinancialEngine.format_money(preview_total)
                    lbl_add_sub.height = dp(18)
                    lbl_add_sub.opacity = 1
                    return
            lbl_add_main.text = 'AJOUTER'
            lbl_add_sub.text = FinancialEngine.format_money(q * p)
            lbl_add_sub.height = dp(18)
            lbl_add_sub.opacity = 1

        def _perform_add(x):
            q_val = FinancialEngine.to_decimal(self.qty_field.text or '1')
            p_val = FinancialEngine.to_decimal(self.price_field.text or '0') if (not hide_price_ui and hasattr(self, 'price_field')) else curr_price
            valid, err_msg = FinancialEngine.validate_item_bounds(q_val, p_val, 0)
            if not valid:
                self.notify(err_msg, 'error')
                return
            if not hide_price_ui:
                quantized_input_p = FinancialEngine.quantize_money(p_val)
                if self.price_manually_edited_in_dialog and quantized_input_p != curr_price:
                    temp_product['price'] = float(quantized_input_p)
                    temp_product['is_user_edited_price'] = True
                else:
                    temp_product['price'] = float(curr_price)
                    temp_product['is_user_edited_price'] = False
            if is_virtual and hasattr(self, 'add_name_field'):
                custom_nm = self.add_name_field.get_value().strip()
                if custom_nm:
                    temp_product['_custom_virtual_name'] = custom_nm
            self.qty_field.text = FinancialEngine.format_qty(q_val)
            if self.add_to_cart(temp_product) and getattr(self, 'dialog', None):
                self.dialog.dismiss()

        self.btn_add.bind(on_release=_perform_add)

        def _delta_qty(delta: int):
            v = FinancialEngine.to_decimal(self.qty_field.text or '0') + Decimal(delta)
            if v < Decimal('1'):
                v = Decimal('1')
            self.qty_field.text = FinancialEngine.format_qty(v)
            _update_btn_text()

        btn_plus.bind(on_release=lambda x: _delta_qty(1))
        btn_minus.bind(on_release=lambda x: _delta_qty(-1))

        def _active_field():
            if self.active_input_target == 'name':
                return None
            if hide_price_ui:
                return self.qty_field
            return self.price_field if self.active_input_target == 'price' else self.qty_field

        def _add_digit(digit: str):
            fld = _active_field()
            if not fld:
                return
            if not hide_price_ui and self.active_input_target == 'price':
                self.price_manually_edited_in_dialog = True
            cur_txt = fld.text
            if self.input_reset_mode:
                fld.text = '0.' if digit == '.' else digit
                self.input_reset_mode = False
            elif digit == '.':
                if '.' not in cur_txt:
                    fld.text = '0.' if not cur_txt else f'{cur_txt}.'
            elif cur_txt == '0':
                fld.text = digit
            else:
                fld.text = cur_txt + digit
            _update_btn_text()

        def _backspace(x=None):
            fld = _active_field()
            if not fld:
                return
            if not hide_price_ui and self.active_input_target == 'price':
                self.price_manually_edited_in_dialog = True
            self.input_reset_mode = False
            if fld.text:
                fld.text = fld.text[:-1]
            _update_btn_text()

        grid = MDGridLayout(cols=3, spacing=dp(8), size_hint_y=1)
        for key in ('7', '8', '9', '4', '5', '6', '1', '2', '3', '.', '0', 'DEL'):
            if key == 'DEL':
                del_card = MDCard(md_bg_color=(1, 0.93, 0.93, 1), line_color=(0.94, 0.78, 0.78, 1), line_width=1, radius=[12], elevation=0, ripple_behavior=True, on_release=_backspace)
                d_fl = MDFloatLayout()
                d_fl.add_widget(MDIcon(icon='backspace-outline', theme_text_color='Custom', text_color=(0.82, 0.14, 0.14, 1), font_size='22sp', size_hint=(None, None), size=(dp(24), dp(24)), halign='center', valign='middle', pos_hint={'center_x': 0.5, 'center_y': 0.5}))
                del_card.add_widget(d_fl)
                grid.add_widget(del_card)
            else:
                key_card = MDCard(md_bg_color=(0.96, 0.97, 0.99, 1), line_color=(0.88, 0.90, 0.94, 1), line_width=1, radius=[12], elevation=0, ripple_behavior=True, on_release=lambda x, k=key: _add_digit(k))
                key_card.add_widget(MDLabel(text=key, halign='center', valign='middle', font_size='21sp', bold=True, theme_text_color='Custom', text_color=(0.12, 0.14, 0.18, 1)))
                grid.add_widget(key_card)
        content.add_widget(grid)

        buttons_box = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint_y=None, height=dp(52))
        buttons_box.add_widget(self._ui_card_btn('ANNULER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), size_hint_x=0.35, height=52, on_release=lambda x: self.dialog.dismiss()))
        buttons_box.add_widget(self.btn_add)
        content.add_widget(buttons_box)

        _upd_colors()
        _update_btn_text()
        self.dialog = MDDialog(title='', type='custom', content_cls=content, buttons=[], size_hint=(0.90, None), radius=[20, 20, 20, 20])
        self.dialog.open()

    def add_to_cart(self, product: dict) -> bool:
        raw_q = self.qty_field.text if hasattr(self, 'qty_field') else '1'
        qty = FinancialEngine.to_decimal(raw_q)
        is_manual_price = bool(product.get('is_user_edited_price', False))
        final_price = (
            FinancialEngine.quantize_money(product.get('price', 0))
            if is_manual_price
            else self._resolve_unit_price(product, self.current_mode)
        )
        valid, err_msg = FinancialEngine.validate_item_bounds(qty, final_price, product.get('tva', 0))
        if not valid:
            self.notify(err_msg, 'error')
            return False

        stock_check = self._check_stock_availability(product, qty)
        if not stock_check['allowed']:
            self.play_sound('error')
            self.show_stock_insufficient_dialog(
                product.get('name', 'Article'),
                stock_check['available'],
                stock_check['requested'],
                location_label=stock_check.get('location_label'),
                depot_qty=stock_check.get('depot_qty'),
            )
            return False

        if ServerProtocol.is_default_product(product):
            count = sum(1 for item in self.cart if str(item.get('name', '')).startswith('Autre Article'))
            custom_nm = str(product.get('_custom_virtual_name', '') or '').strip()
            new_name = custom_nm if custom_nm else f'Autre Article {count + 1}'
            self.cart.append({
                'id': product['id'],
                'name': new_name,
                'price': float(final_price),
                'qty': float(FinancialEngine.quantize_qty(qty)),
                'tva': 0.0,
                'original_unit_price': float(final_price),
                'barcode': str(product.get('barcode', '')).strip(),
                'ref': str(product.get('ref') or product.get('product_ref') or ''),
            })
            self.update_cart_button()
            self.notify(f'Ajouté : {new_name}', 'success')
            return True

        existing = next(
            (
                item for item in self.cart
                if str(item.get('id')) == str(product.get('id'))
                and bool(item.get('is_user_edited_price', False)) == is_manual_price
            ),
            None,
        )
        if existing:
            new_qty = FinancialEngine.quantize_qty(FinancialEngine.to_decimal(existing['qty']) + qty)
            existing['qty'] = float(new_qty)
            if is_manual_price:
                existing['price'] = float(final_price)
        else:
            self.cart.append({
                'id': product['id'],
                'name': product.get('name', 'Article'),
                'price': float(final_price),
                'qty': float(FinancialEngine.quantize_qty(qty)),
                'tva': float(FinancialEngine.to_decimal(product.get('tva', 0))),
                'original_unit_price': float(final_price),
                'has_promo': bool(product.get('has_promo', False)),
                'original_price': float(FinancialEngine.to_decimal(product.get('original_price', final_price))),
                'price_semi': float(FinancialEngine.to_decimal(product.get('price_semi', 0))),
                'price_wholesale': float(FinancialEngine.to_decimal(product.get('price_wholesale', 0))),
                'special_prices': list(product.get('special_prices') or []),
                'is_user_edited_price': is_manual_price,
                'is_special_price': False,
                'barcode': str(product.get('barcode', '')).strip(),
                'ref': str(product.get('ref') or product.get('product_ref') or ''),
                'stock': float(FinancialEngine.to_decimal(product.get('stock', 0))),
                'stock_store': float(FinancialEngine.to_decimal(product.get('stock_store', product.get('stock', 0)))),
                'stock_warehouse': float(FinancialEngine.to_decimal(product.get('stock_warehouse', 0))),
            })

        if not is_manual_price:
            self._recalculate_and_apply_special_pricing(product['id'])

        self._hide_cart_products_from_rv()
        self.update_cart_button()
        has_sp = any(str(it.get('id')) == str(product.get('id')) and it.get('is_special_price') for it in self.cart)
        self.notify('Ajouté (Tarif spécial appliqué)' if has_sp else 'Ajouté au panier', 'success')
        if getattr(self, 'search_field', None):
            Clock.schedule_once(lambda x: setattr(self.search_field, 'focus', True), 0.2)
        return True

    def update_cart_button(self):
        count = len(self.cart)
        is_invoice = self.current_mode in ('invoice_sale', 'invoice_purchase', 'proforma')
        ht, tva = FinancialEngine.calculate_cart_totals(self.cart, is_invoice)
        total = ht + tva
        if self.lbl_cart_count:
            self.lbl_cart_count.text = f'PANIER ({count})'
        if self.lbl_cart_total:
            if self.current_mode in ('transfer', 'request_stock', 'order_purchase', 'stock_in', 'stock_out'):
                self.lbl_cart_total.text = ''
            else:
                self.lbl_cart_total.text = FinancialEngine.format_money(total)

    def remove_from_cart(self, item: dict):
        prod_id = item.get('id') if item else None
        if item in self.cart:
            self.cart.remove(item)
        if prod_id is not None and not item.get('is_user_edited_price', False):
            self._recalculate_and_apply_special_pricing(prod_id)
        self.refresh_cart_screen_items()
        self.update_cart_button()
        if prod_id is not None and not ServerProtocol.is_default_product(item):
            if str(prod_id) not in self._get_cart_product_ids():
                self._refresh_products_view_preserving_filters()

    def recalculate_cart_prices(self):
        if not self.cart or not self.selected_entity:
            return
        if self.current_mode not in ('sale', 'return_sale', 'invoice_sale', 'proforma'):
            return
        processed_pids = set()
        for item in list(self.cart):
            pid_str = str(item.get('id', ''))
            if pid_str in processed_pids:
                continue
            processed_pids.add(pid_str)
            if ServerProtocol.is_default_product(item):
                continue
            self._recalculate_and_apply_special_pricing(item.get('id'))
        self.update_cart_button()
        if self.sm.current == 'cart':
            self.refresh_cart_screen_items()
        self.notify('Prix mis à jour selon le client', 'info')

    def _build_cart_screen(self):
        class _PillSelectorCard(MDCard):
            text = StringProperty('')
            icon = StringProperty('')

            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                self.orientation = 'horizontal'
                self.size_hint_y = None
                self.height = dp(44)
                self.radius = [12]
                self.elevation = 0
                self.ripple_behavior = True
                self.padding = [dp(10), 0, dp(10), 0]
                self.spacing = dp(6)

                self._ico = MDIcon(
                    icon=self.icon,
                    theme_text_color='Custom',
                    text_color=(1, 1, 1, 1),
                    font_size='19sp',
                    size_hint_x=None,
                    width=dp(22),
                    pos_hint={'center_y': 0.5},
                )
                self._lbl = MDLabel(
                    text=self.text,
                    bold=True,
                    font_size='13.5sp',
                    font_name='ArabicFont',
                    theme_text_color='Custom',
                    text_color=(1, 1, 1, 1),
                    halign='center',
                    valign='middle',
                    shorten=True,
                    shorten_from='right',
                    pos_hint={'center_y': 0.5},
                )
                self.add_widget(self._ico)
                self.add_widget(self._lbl)
                self.bind(
                    text=lambda inst, val: setattr(self._lbl, 'text', val),
                    icon=lambda inst, val: setattr(self._ico, 'icon', val),
                )

        class _ValidateCartButton(MDCard):
            text = StringProperty('')
            icon = StringProperty('check-circle-outline')

            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                self.orientation = 'horizontal'
                self.size_hint = (1, None)
                self.height = dp(52)
                self.radius = [14]
                self.elevation = 2
                self.ripple_behavior = True
                self.spacing = dp(8)

                self._ico = MDIcon(
                    icon=self.icon,
                    theme_text_color='Custom',
                    text_color=(1, 1, 1, 1),
                    font_size='22sp',
                    size_hint_x=None,
                    width=dp(24),
                    pos_hint={'center_y': 0.5},
                )
                self._lbl = MDLabel(
                    text=self.text,
                    bold=True,
                    font_size='15.5sp',
                    theme_text_color='Custom',
                    text_color=(1, 1, 1, 1),
                    adaptive_width=True,
                    valign='middle',
                    pos_hint={'center_y': 0.5},
                )
                self.add_widget(MDBoxLayout())
                self.add_widget(self._ico)
                self.add_widget(self._lbl)
                self.add_widget(MDBoxLayout())
                self.bind(
                    text=lambda inst, val: setattr(self._lbl, 'text', val),
                    icon=lambda inst, val: setattr(self._ico, 'icon', val),
                )

        screen = MDScreen(name='cart')
        screen.md_bg_color = (0.95, 0.96, 0.98, 1)
        layout = MDBoxLayout(orientation='vertical')

        cart_header = MDBoxLayout(orientation='vertical', adaptive_height=True, md_bg_color=(1, 1, 1, 1))
        self.cart_toolbar = self._create_modern_header(
            'Panier',
            on_back=lambda x: self.back_to_products(),
            mode_icon='cart-check',
        )
        cart_header.add_widget(self.cart_toolbar)

        self.cart_selectors_bar = MDCard(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(64),
            padding=[dp(12), dp(10)],
            spacing=dp(10),
            radius=[0],
            elevation=0,
            md_bg_color=(1, 1, 1, 1),
        )
        self.btn_ent_screen = _PillSelectorCard(
            text='Client',
            icon='account-outline',
            size_hint_x=0.5,
            md_bg_color=self.theme_cls.primary_color,
            on_release=self.handle_entity_button_click,
        )
        self.btn_loc_screen = _PillSelectorCard(
            text='Magasin',
            icon='store',
            size_hint_x=0.5,
            md_bg_color=self.theme_cls.primary_color,
            on_release=self.toggle_location,
        )
        self.cart_selectors_bar.add_widget(self.btn_ent_screen)
        self.cart_selectors_bar.add_widget(self.btn_loc_screen)
        cart_header.add_widget(self.cart_selectors_bar)
        cart_header.add_widget(MDSeparator(height=dp(1), color=(0.89, 0.91, 0.94, 1)))
        layout.add_widget(cart_header)

        self.rv_cart = CartRecycleView()
        layout.add_widget(self.rv_cart)

        self.footer_card = MDCard(
            orientation='vertical',
            size_hint_y=None,
            adaptive_height=True,
            padding=[dp(16), dp(14), dp(16), dp(14)],
            spacing=dp(10),
            radius=[22, 22, 0, 0],
            elevation=2,
            md_bg_color=(1, 1, 1, 1),
            line_color=(0.88, 0.90, 0.94, 1),
            line_width=1,
        )
        self.lbl_cart_breakdown = MDLabel(
            text='',
            font_style='Caption',
            bold=True,
            theme_text_color='Secondary',
            halign='center',
            size_hint_y=None,
            height=0,
            opacity=0,
        )
        total_row = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(36))
        self.lbl_total_title = MDLabel(text='TOTAL :', bold=True, font_style='Subtitle1', theme_text_color='Secondary', valign='middle')
        self.lbl_cart_screen_total = MDLabel(text='0,00 DA', halign='right', valign='middle', font_style='H5', bold=True, theme_text_color='Primary')
        total_row.add_widget(self.lbl_total_title)
        total_row.add_widget(self.lbl_cart_screen_total)

        self.btn_validate_cart = _ValidateCartButton(
            text='VALIDER LA COMMANDE',
            icon='check-circle-outline',
            md_bg_color=(0, 0.65, 0.25, 1),
            on_release=self.validate_cart_action,
        )
        self.footer_card.add_widget(self.lbl_cart_breakdown)
        self.footer_card.add_widget(total_row)
        self.footer_card.add_widget(self.btn_validate_cart)
        layout.add_widget(self.footer_card)
        screen.add_widget(layout)
        return screen

    def _show_empty_cart_dialog(self, title: str = 'Panier vide', message: str = 'Veuillez ajouter au moins un produit pour continuer.'):
        if getattr(self, 'dialog', None):
            try:
                self.dialog.dismiss()
            except Exception:
                pass
        self.dialog = self._ui_info_dialog(
            title=title,
            message=message,
            icon='cart-off',
            accent_color=(0.88, 0.45, 0.0, 1),
            soft_bg=(1, 0.95, 0.88, 1),
            border_color=(0.94, 0.82, 0.64, 1),
            markup=False,
        )

    def open_cart_screen(self, x=None):
        if not self.cart:
            self._show_empty_cart_dialog('Panier vide', 'Veuillez ajouter au moins un produit pour continuer.')
            return
        if self.current_mode == 'request_stock':
            self.refresh_cart_screen_items()
            self.sm.transition.direction = 'left'
            self.sm.current = 'cart'
            return
        if self.current_mode not in ('transfer', 'remote_transfer_out', 'remote_transfer_in', 'remote_return_client', 'remote_return_supplier') and self.selected_entity is None:
            self.show_entity_selection_dialog(None, next_action=lambda: self.open_cart_screen(None))
            return
        self.refresh_cart_screen_items()
        self.sm.transition.direction = 'left'
        self.sm.current = 'cart'

    def back_to_products(self):
        self._hide_cart_products_from_rv()
        self.sm.transition.direction = 'right'
        self.sm.current = 'products'

    def handle_entity_button_click(self, instance):
        if self.current_mode == 'transfer':
            self.toggle_location(instance)
        else:
            self.show_entity_selection_dialog(instance)

    def toggle_location(self, x=None):
        if self.current_mode in ('stock_in', 'stock_out'):
            self.notify("L'emplacement est fixé sur le magasin principal pour cette opération.", 'info')
            return
        if self.user_sales_mode == LOC_TRUCK:
            if self.current_mode == 'transfer':
                self.selected_location = LOC_WAREHOUSE if self.selected_location == LOC_STORE else LOC_STORE
                self.update_location_display()
                txt = 'Magasin  >>>  VAN' if self.selected_location == LOC_STORE else 'VAN  >>>  Magasin'
                if hasattr(self, 'btn_ent_screen'):
                    self.btn_ent_screen.text = txt
                if hasattr(self, 'prod_toolbar'):
                    self.prod_toolbar.subtitle = txt
            else:
                self.notify('Mode VAN : emplacement fixe.', 'info')
            return
        self.selected_location = LOC_WAREHOUSE if self.selected_location == LOC_STORE else LOC_STORE
        self.update_location_display()
        if self.current_mode == 'transfer':
            src = 'Magasin' if self.selected_location == LOC_STORE else 'Dépôt'
            dst = 'Dépôt' if self.selected_location == LOC_STORE else 'Magasin'
            txt = f'{src}  >>>  {dst}'
            if hasattr(self, 'btn_ent_screen'):
                self.btn_ent_screen.text = txt
            if hasattr(self, 'prod_toolbar'):
                self.prod_toolbar.subtitle = txt

    def update_location_display(self):
        if not hasattr(self, 'btn_loc_screen'):
            return
        if self.user_sales_mode == LOC_TRUCK and self.current_mode != 'transfer':
            self.btn_loc_screen.text = 'VAN'
            self.btn_loc_screen.icon = 'truck'
            self.btn_loc_screen.md_bg_color = (0.6, 0.4, 0.2, 1)
            self.selected_location = LOC_STORE
        elif self.selected_location == LOC_STORE:
            self.btn_loc_screen.text = 'MAGASIN'
            self.btn_loc_screen.icon = 'store'
            self.btn_loc_screen.md_bg_color = self.theme_cls.primary_color
        else:
            self.btn_loc_screen.text = 'DÉPÔT'
            self.btn_loc_screen.icon = 'warehouse'
            self.btn_loc_screen.md_bg_color = (0.8, 0.4, 0, 1)

    def refresh_cart_screen_items(self):
        is_invoice = self.current_mode in ('invoice_sale', 'invoice_purchase', 'proforma')
        total_ht, total_tva = FinancialEngine.calculate_cart_totals(self.cart, is_invoice)
        timbre = Decimal('0.00')
        if self.current_mode in ('invoice_sale', 'invoice_purchase'):
            if ServerProtocol.is_cash_payment(self.editing_payment_method):
                timbre = FinancialEngine.calculate_stamp_duty(total_ht + total_tva)
        total_ttc = FinancialEngine.quantize_money(total_ht + total_tva + timbre)

        mode_colors = {
            'sale': (0.06, 0.56, 0.24, 1),
            'purchase': (0.88, 0.42, 0.0, 1),
            'invoice_sale': (0.09, 0.44, 0.84, 1),
            'invoice_purchase': (0.76, 0.14, 0.22, 1),
            'proforma': (0.5, 0.12, 0.65, 1),
            'order_purchase': (0.0, 0.5, 0.52, 1),
            'return_sale': (0.82, 0.12, 0.12, 1),
            'return_purchase': (0.0, 0.55, 0.55, 1),
            'stock_in': (0.15, 0.38, 0.75, 1),
            'stock_out': (0.48, 0.28, 0.12, 1),
            'transfer': (0.5, 0.1, 0.58, 1),
            'request_stock': (0.09, 0.44, 0.84, 1),
            'remote_transfer_out': (0.4, 0.1, 0.8, 1),
            'remote_transfer_in': (0.4, 0.1, 0.8, 1),
            'remote_return_client': (0.4, 0.1, 0.8, 1),
            'remote_return_supplier': (0.4, 0.1, 0.8, 1),
        }
        hdr_col = mode_colors.get(self.current_mode, (0.09, 0.44, 0.84, 1))
        self.cart_toolbar.title = f'Panier ({len(self.cart)})'
        self.cart_toolbar.subtitle = self.prod_toolbar.title if hasattr(self, 'prod_toolbar') else ''
        self.cart_toolbar.md_bg_color = hdr_col
        self.cart_toolbar.mode_icon = 'swap-horizontal' if self.current_mode == 'transfer' else 'cart-check'

        self.update_location_display()
        hide_loc = self.current_mode in (
            'stock_in', 'stock_out', 'order_purchase', 'request_stock',
            'remote_transfer_out', 'remote_transfer_in',
            'remote_return_client', 'remote_return_supplier', 'proforma',
        )
        if hasattr(self, 'cart_selectors_bar'):
            self.cart_selectors_bar.spacing = 0 if hide_loc else dp(10)

        if hide_loc:
            self.btn_ent_screen.size_hint_x = 1
            self.btn_loc_screen.disabled = True
            self.btn_loc_screen.opacity = 0
            self.btn_loc_screen.size_hint_x = 0
            self.btn_loc_screen.width = 0
        else:
            self.btn_ent_screen.size_hint_x = 0.5
            self.btn_loc_screen.disabled = False
            self.btn_loc_screen.opacity = 1
            self.btn_loc_screen.size_hint_x = 0.5

        is_qty_only = self.current_mode in ('request_stock', 'transfer', 'stock_in', 'stock_out', 'order_purchase')
        if is_qty_only:
            tot_q = sum((FinancialEngine.to_decimal(it.get('qty', 0)) for it in self.cart), Decimal('0'))
            self.lbl_total_title.text = f'Résumé ({len(self.cart)} art.) :'
            self.lbl_cart_screen_total.text = f'Qté tot. : {FinancialEngine.format_qty(tot_q)}'
            self.lbl_cart_screen_total.opacity = 1
            if hasattr(self, 'lbl_cart_breakdown'):
                self.lbl_cart_breakdown.text = ''
                self.lbl_cart_breakdown.height = 0
                self.lbl_cart_breakdown.opacity = 0
        else:
            self.lbl_total_title.text = 'TOTAL (+Timbre) :' if timbre > 0 else 'TOTAL :'
            self.lbl_cart_screen_total.text = FinancialEngine.format_money(total_ttc)
            self.lbl_cart_screen_total.opacity = 1
            if hasattr(self, 'lbl_cart_breakdown'):
                parts = []
                if total_tva > 0 or timbre > 0:
                    parts.append(f'HT : {FinancialEngine.format_money(total_ht)}')
                if total_tva > 0:
                    parts.append(f'TVA : {FinancialEngine.format_money(total_tva)}')
                if timbre > 0:
                    parts.append(f'Timbre : {FinancialEngine.format_money(timbre)}')
                if parts:
                    self.lbl_cart_breakdown.text = '  •  '.join(parts)
                    self.lbl_cart_breakdown.height = dp(20)
                    self.lbl_cart_breakdown.opacity = 1
                else:
                    self.lbl_cart_breakdown.text = ''
                    self.lbl_cart_breakdown.height = 0
                    self.lbl_cart_breakdown.opacity = 0

        if self.current_mode == 'request_stock':
            self.btn_ent_screen.text = 'Demande de Stock (VAN)'
            self.btn_ent_screen.icon = 'truck-delivery'
            self.btn_ent_screen.md_bg_color = (0.09, 0.44, 0.84, 1)
            self.btn_ent_screen.disabled = True
            self.btn_validate_cart.text = 'ENVOYER LA DEMANDE'
            self.btn_validate_cart.icon = 'send-check'
            self.btn_validate_cart.md_bg_color = (0.09, 0.44, 0.84, 1)
        elif self.current_mode in ('remote_transfer_out', 'remote_transfer_in', 'remote_return_client', 'remote_return_supplier'):
            self.btn_ent_screen.disabled = True
            self.btn_ent_screen.icon = 'store-marker-outline'
            t_name = getattr(self, 'target_remote_server', {}).get('name', '')
            if self.current_mode == 'remote_transfer_out':
                self.btn_ent_screen.text = self.fix_text(f'Envoi vers : {t_name}')
                self.btn_validate_cart.text = "VALIDER L'ENVOI"
            elif self.current_mode == 'remote_transfer_in':
                self.btn_ent_screen.text = self.fix_text(f'Réception de : {t_name}')
                self.btn_validate_cart.text = 'VALIDER LA RÉCEPTION'
            elif self.current_mode == 'remote_return_client':
                self.btn_ent_screen.text = self.fix_text(f'Retour (RC) de : {t_name}')
                self.btn_validate_cart.text = 'VALIDER RETOUR CL.'
            elif self.current_mode == 'remote_return_supplier':
                self.btn_ent_screen.text = self.fix_text(f'Retour (RF) vers : {t_name}')
                self.btn_validate_cart.text = 'VALIDER RETOUR FR.'
            self.btn_ent_screen.md_bg_color = (0.4, 0.1, 0.8, 1)
            self.btn_validate_cart.icon = 'check-circle-outline'
            self.btn_validate_cart.md_bg_color = (0.4, 0.1, 0.8, 1)
        elif self.current_mode in ('transfer', 'stock_in', 'stock_out', 'order_purchase'):
            self.btn_ent_screen.disabled = False
            if self.current_mode == 'transfer':
                if self.user_sales_mode == LOC_TRUCK:
                    self.btn_ent_screen.text = 'Magasin  >>>  VAN' if self.selected_location == LOC_STORE else 'VAN  >>>  Magasin'
                else:
                    src = 'Magasin' if self.selected_location == LOC_STORE else 'Dépôt'
                    dst = 'Dépôt' if self.selected_location == LOC_STORE else 'Magasin'
                    self.btn_ent_screen.text = f'{src}  >>>  {dst}'
                self.btn_ent_screen.icon = 'swap-horizontal'
                self.btn_ent_screen.md_bg_color = (0.5, 0, 0.5, 1)
                self.btn_validate_cart.text = 'VALIDER LE TRANSFERT'
                self.btn_validate_cart.icon = 'swap-horizontal-bold'
                self.btn_validate_cart.md_bg_color = (0.5, 0, 0.5, 1)
            else:
                default_lbl = 'Client' if self.current_mode == 'stock_out' else 'Fournisseur'
                if self.selected_entity:
                    self.btn_ent_screen.text = self.fix_text(self.selected_entity.get('name', default_lbl))
                self.btn_ent_screen.icon = 'account-outline' if self.current_mode == 'stock_out' else 'truck-outline'
                self.btn_ent_screen.md_bg_color = (0, 0.55, 0.58, 1) if self.current_mode == 'stock_out' else (0.85, 0.42, 0, 1)
                self.btn_validate_cart.text = 'VALIDER COMMANDE' if self.current_mode == 'order_purchase' else 'VALIDER LA SAISIE'
                self.btn_validate_cart.icon = 'check-circle-outline'
                self.btn_validate_cart.md_bg_color = (0.09, 0.44, 0.84, 1)
        else:
            self.btn_ent_screen.disabled = False
            is_supp_m = self.current_mode in ('purchase', 'return_purchase', 'invoice_purchase')
            if self.selected_entity:
                self.btn_ent_screen.text = self.fix_text(self.selected_entity.get('name', 'Client'))
            self.btn_ent_screen.icon = 'truck-outline' if is_supp_m else 'account-outline'
            self.btn_ent_screen.md_bg_color = (0.85, 0.42, 0, 1) if is_supp_m else (0, 0.55, 0.58, 1)
            self.btn_validate_cart.text = 'VALIDER LA COMMANDE'
            self.btn_validate_cart.icon = 'check-circle-outline'
            self.btn_validate_cart.md_bg_color = (0, 0.65, 0.25, 1)

        rv_data = []
        for item in self.cart:
            p = FinancialEngine.to_decimal(item.get('price', 0))
            q = FinancialEngine.to_decimal(item.get('qty', 0))
            t_rate = FinancialEngine.to_decimal(item.get('tva', 0)) if is_invoice else Decimal('0')
            line_ht = FinancialEngine.quantize_money(p * q)
            line_tva = FinancialEngine.quantize_money(line_ht * (t_rate / Decimal('100')))
            line_ttc = line_ht + line_tva
            q_disp = FinancialEngine.format_qty(q)
            b_icon = 'pencil-plus-outline' if ServerProtocol.is_default_product(item) else 'package-variant'
            if is_qty_only:
                details_text = f'Quantité : {q_disp}'
                subtotal_text = ''
                d_color = [0.08, 0.42, 0.78, 1]
            else:
                details_text = f'{FinancialEngine.format_money(p)} x {q_disp}'
                if t_rate > 0 and is_invoice:
                    details_text += f' (+{int(t_rate)}% TVA)'
                subtotal_text = FinancialEngine.format_money(line_ttc)
                if item.get('is_special_price'):
                    details_text += ' (Spécial)'
                    d_color = [0.05, 0.48, 0.42, 1]
                else:
                    d_color = [0.06, 0.48, 0.24, 1]
            rv_data.append({
                'name': item.get('name', 'Produit'),
                'details': details_text,
                'subtotal': subtotal_text,
                'd_color': d_color,
                'badge_icon': b_icon,
                'can_delete': True,
                'raw_item': item,
            })
        self.rv_cart.data = rv_data
        self.rv_cart.refresh_from_data()

    def edit_cart_item(self, item: dict):
        is_invoice = self.current_mode in ('invoice_sale', 'invoice_purchase', 'proforma')
        is_request = self.current_mode == 'request_stock'
        hide_price_ui = self.current_mode in ('transfer', 'stock_in', 'stock_out', 'order_purchase') or is_request
        raw_name = item.get('name', 'Produit')
        is_virtual = ServerProtocol.is_default_product(item) or str(raw_name).startswith('Autre Article')

        base_h = 420 if hide_price_ui else 505
        if is_virtual:
            base_h += 72
        dialog_height = min(dp(base_h), Window.height * 0.85)

        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, height=dialog_height, padding=[0, 0, 0, dp(2)])
        self.active_edit_target = 'qty'
        self.input_reset_mode = True
        self.name_cleared_once = False
        self.price_edited_in_cart_dialog = False

        def _upd_colors():
            act_bg, act_border = (0.93, 0.99, 0.95, 1), (0.05, 0.62, 0.28, 1)
            inact_bg, inact_border = (0.96, 0.97, 0.98, 1), (0.86, 0.88, 0.93, 1)
            for attr, key in (('edit_qty_card', 'qty'), ('edit_price_card', 'price'), ('edit_tva_card', 'tva'), ('edit_name_card', 'name')):
                card = getattr(self, attr, None)
                if card:
                    is_act = self.active_edit_target == key
                    card.md_bg_color = act_bg if is_act else inact_bg
                    card.line_color = act_border if is_act else inact_border
                    card.line_width = 1.4 if is_act else 1.0

        if is_virtual:
            self.edit_name_card = MDCard(size_hint=(1, None), height=dp(62), radius=[12], elevation=0, padding=[dp(12), dp(4)], line_width=1)
            self.edit_name_field = SmartTextField(
                text=raw_name,
                hint_text="Nom de l'article",
                font_size='18sp',
                halign='center',
                mode='line',
                line_color_normal=(0, 0, 0, 0),
                line_color_focus=(0, 0, 0, 0),
                pos_hint={'center_y': 0.5},
            )

            def _on_name_touch(inst, touch):
                if inst.collide_point(*touch.pos):
                    self.active_edit_target = 'name'
                    _upd_colors()
                    if not self.name_cleared_once:
                        inst.set_raw_value('')
                        self.name_cleared_once = True
                return False

            self.edit_name_field.bind(on_touch_down=_on_name_touch)
            self.edit_name_card.add_widget(self.edit_name_field)
            content.add_widget(self.edit_name_card)
        else:
            for attr in ('edit_name_field', 'edit_name_card'):
                if hasattr(self, attr):
                    delattr(self, attr)
            lbl_title = self._ui_wrap_label(self.fix_text(raw_name), font_style='Subtitle1', halign='center', bold=True, theme_color='Primary', min_h=22)
            lbl_title.font_size = '16sp'
            lbl_title.max_lines = 2
            content.add_widget(lbl_title)

        orig_item_price_dec = FinancialEngine.to_decimal(item.get('price', 0))
        if not hide_price_ui:
            def _select_edit_price(*args):
                if self.active_edit_target != 'price':
                    self.input_reset_mode = True
                self.active_edit_target = 'price'
                _upd_colors()

            price_tva_row = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint_y=None, height=dp(62))
            self.edit_price_card = MDCard(
                orientation='vertical',
                size_hint_x=0.65 if is_invoice else 1,
                size_hint_y=None,
                height=dp(62),
                radius=[12],
                elevation=0,
                padding=[dp(10), dp(5)],
                spacing=dp(2),
                ripple_behavior=True,
                on_release=_select_edit_price,
            )
            self.edit_price_card.add_widget(MDLabel(text='Prix Unitaire (DA)', font_style='Caption', bold=True, halign='center', theme_text_color='Secondary', size_hint_y=None, height=dp(15)))
            self.edit_price_field = MDLabel(
                text=FinancialEngine.format_qty(orig_item_price_dec),
                font_size='23sp',
                bold=True,
                halign='center',
                valign='middle',
                theme_text_color='Custom',
                text_color=(0.1, 0.12, 0.16, 1),
            )
            self.edit_price_card.add_widget(self.edit_price_field)
            price_tva_row.add_widget(self.edit_price_card)

            if is_invoice:
                def _select_edit_tva(*args):
                    if self.active_edit_target != 'tva':
                        self.input_reset_mode = True
                    self.active_edit_target = 'tva'
                    _upd_colors()

                self.edit_tva_card = MDCard(
                    orientation='vertical',
                    size_hint_x=0.35,
                    size_hint_y=None,
                    height=dp(62),
                    radius=[12],
                    elevation=0,
                    padding=[dp(8), dp(5)],
                    spacing=dp(2),
                    ripple_behavior=True,
                    on_release=_select_edit_tva,
                )
                self.edit_tva_card.add_widget(MDLabel(text='TVA %', font_style='Caption', bold=True, halign='center', theme_text_color='Secondary', size_hint_y=None, height=dp(15)))
                self.edit_tva_field = MDLabel(
                    text=FinancialEngine.format_qty(item.get('tva', 0)),
                    font_size='22sp',
                    bold=True,
                    halign='center',
                    valign='middle',
                    theme_text_color='Custom',
                    text_color=(0.1, 0.12, 0.16, 1),
                )
                self.edit_tva_card.add_widget(self.edit_tva_field)
                price_tva_row.add_widget(self.edit_tva_card)
            else:
                for attr in ('edit_tva_field', 'edit_tva_card'):
                    if hasattr(self, attr):
                        delattr(self, attr)

            content.add_widget(price_tva_row)
        else:
            for attr in ('edit_price_field', 'edit_price_card', 'edit_tva_field', 'edit_tva_card'):
                if hasattr(self, attr):
                    delattr(self, attr)

        def _select_edit_qty(*args):
            if self.active_edit_target != 'qty':
                self.input_reset_mode = True
            self.active_edit_target = 'qty'
            _upd_colors()

        qty_row = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint_y=None, height=dp(58))
        btn_minus = self._ui_icon_pill('minus', (1, 0.93, 0.93, 1), (0.82, 0.12, 0.12, 1), size_dp=56, radius=12, icon_size='24sp', border_color=(0.94, 0.74, 0.74, 1), clickable=True)
        btn_minus.height = dp(58)

        self.edit_qty_card = MDCard(
            orientation='vertical',
            size_hint_x=1,
            size_hint_y=None,
            height=dp(58),
            radius=[12],
            elevation=0,
            padding=[dp(10), dp(4)],
            spacing=dp(1),
            ripple_behavior=True,
            on_release=_select_edit_qty,
        )
        self.edit_qty_card.add_widget(MDLabel(text='Quantité', font_style='Caption', bold=True, halign='center', theme_text_color='Secondary', size_hint_y=None, height=dp(15)))
        self.edit_qty_field = MDLabel(text=FinancialEngine.format_qty(item.get('qty', 1)), font_size='25sp', bold=True, halign='center', valign='middle', theme_text_color='Custom', text_color=(0.1, 0.12, 0.16, 1))
        self.edit_qty_card.add_widget(self.edit_qty_field)

        btn_plus = self._ui_icon_pill('plus', (0.90, 0.98, 0.92, 1), (0.04, 0.58, 0.22, 1), size_dp=56, radius=12, icon_size='24sp', border_color=(0.68, 0.88, 0.74, 1), clickable=True)
        btn_plus.height = dp(58)

        qty_row.add_widget(btn_minus)
        qty_row.add_widget(self.edit_qty_card)
        qty_row.add_widget(btn_plus)
        content.add_widget(qty_row)

        self.btn_save_edit = MDCard(
            orientation='vertical',
            size_hint_x=0.65,
            size_hint_y=None,
            height=dp(52),
            radius=[12],
            elevation=1,
            md_bg_color=(0.04, 0.62, 0.25, 1),
            ripple_behavior=True,
            padding=[dp(8), dp(4)],
            spacing=dp(1),
        )
        lbl_mod_main = MDLabel(text='MODIFIER', bold=True, font_size='14.5sp', halign='center', valign='middle', theme_text_color='Custom', text_color=(1, 1, 1, 1))
        lbl_mod_sub = MDLabel(text='', bold=True, font_size='13sp', halign='center', valign='middle', theme_text_color='Custom', text_color=(1, 1, 1, 0.92), size_hint_y=None, height=0, opacity=0)
        self.btn_save_edit.add_widget(lbl_mod_main)
        self.btn_save_edit.add_widget(lbl_mod_sub)

        def _update_calc():
            if hide_price_ui:
                lbl_mod_sub.text = ''
                lbl_mod_sub.height = 0
                lbl_mod_sub.opacity = 0
                return
            q = FinancialEngine.to_decimal(self.edit_qty_field.text or '0')
            p = (
                FinancialEngine.to_decimal(self.edit_price_field.text or '0')
                if (hasattr(self, 'edit_price_field') and self.price_edited_in_cart_dialog)
                else orig_item_price_dec
            )
            tva = FinancialEngine.to_decimal(self.edit_tva_field.text or '0') if hasattr(self, 'edit_tva_field') else Decimal('0')
            line_ht = FinancialEngine.quantize_money(q * p)
            line_ttc = line_ht + FinancialEngine.quantize_money(line_ht * (tva / Decimal('100')))
            lbl_mod_sub.text = FinancialEngine.format_money(line_ttc)
            lbl_mod_sub.height = dp(18)
            lbl_mod_sub.opacity = 1

        def _delta_qty(delta: int):
            v = FinancialEngine.to_decimal(self.edit_qty_field.text or '0') + Decimal(delta)
            if v < Decimal('1'):
                v = Decimal('1')
            self.edit_qty_field.text = FinancialEngine.format_qty(v)
            _update_calc()

        btn_plus.bind(on_release=lambda x: _delta_qty(1))
        btn_minus.bind(on_release=lambda x: _delta_qty(-1))

        def _active_fld():
            if self.active_edit_target == 'name':
                return None
            if self.active_edit_target == 'price' and hasattr(self, 'edit_price_field'):
                return self.edit_price_field
            if self.active_edit_target == 'tva' and hasattr(self, 'edit_tva_field'):
                return self.edit_tva_field
            return self.edit_qty_field

        def _add_digit(digit: str):
            fld = _active_fld()
            if not fld:
                return
            if self.active_edit_target == 'price':
                self.price_edited_in_cart_dialog = True
            cur_txt = fld.text
            if self.input_reset_mode:
                fld.text = '0.' if digit == '.' else digit
                self.input_reset_mode = False
            elif digit == '.':
                if '.' not in cur_txt:
                    fld.text = '0.' if not cur_txt else f'{cur_txt}.'
            elif cur_txt == '0':
                fld.text = digit
            else:
                fld.text = cur_txt + digit
            _update_calc()

        def _backspace(x=None):
            fld = _active_fld()
            if not fld:
                return
            if self.active_edit_target == 'price':
                self.price_edited_in_cart_dialog = True
            self.input_reset_mode = False
            if fld.text:
                fld.text = fld.text[:-1]
            _update_calc()

        grid = MDGridLayout(cols=3, spacing=dp(8), size_hint_y=1)
        for key in ('7', '8', '9', '4', '5', '6', '1', '2', '3', '.', '0', 'DEL'):
            if key == 'DEL':
                del_card = MDCard(md_bg_color=(1, 0.93, 0.93, 1), line_color=(0.94, 0.78, 0.78, 1), line_width=1, radius=[12], elevation=0, ripple_behavior=True, on_release=_backspace)
                d_fl = MDFloatLayout()
                d_fl.add_widget(MDIcon(icon='backspace-outline', theme_text_color='Custom', text_color=(0.82, 0.14, 0.14, 1), font_size='22sp', size_hint=(None, None), size=(dp(24), dp(24)), halign='center', valign='middle', pos_hint={'center_x': 0.5, 'center_y': 0.5}))
                del_card.add_widget(d_fl)
                grid.add_widget(del_card)
            else:
                key_card = MDCard(md_bg_color=(0.96, 0.97, 0.99, 1), line_color=(0.88, 0.90, 0.94, 1), line_width=1, radius=[12], elevation=0, ripple_behavior=True, on_release=lambda x, k=key: _add_digit(k))
                key_card.add_widget(MDLabel(text=key, halign='center', valign='middle', font_size='21sp', bold=True, theme_text_color='Custom', text_color=(0.12, 0.14, 0.18, 1)))
                grid.add_widget(key_card)
        content.add_widget(grid)

        def _save_changes(x):
            new_q = FinancialEngine.to_decimal(self.edit_qty_field.text or '0')
            new_p = (
                FinancialEngine.to_decimal(self.edit_price_field.text or '0')
                if (hasattr(self, 'edit_price_field') and self.price_edited_in_cart_dialog)
                else orig_item_price_dec
            )
            new_tva = FinancialEngine.to_decimal(self.edit_tva_field.text or '0') if hasattr(self, 'edit_tva_field') else FinancialEngine.to_decimal(item.get('tva', 0))
            valid, err_msg = FinancialEngine.validate_item_bounds(new_q, new_p, new_tva)
            if not valid:
                self.notify(err_msg, 'error')
                return

            prod_data = self._find_product_stock_data(item.get('id'), fallback_item=item)
            if prod_data:
                stock_check = self._check_stock_availability(
                    prod_data,
                    new_q,
                    strict_location=(self.sm.current == 'cart'),
                    exclude_cart_item=item,
                )
                if not stock_check['allowed']:
                    self.play_sound('error')
                    self.show_stock_insufficient_dialog(
                        item.get('name', 'Article'),
                        stock_check['available'],
                        stock_check['requested'],
                        location_label=stock_check.get('location_label'),
                        depot_qty=stock_check.get('depot_qty'),
                    )
                    return

            item['qty'] = float(FinancialEngine.quantize_qty(new_q))
            if hasattr(self, 'edit_tva_field'):
                item['tva'] = float(FinancialEngine.quantize_money(new_tva))
            if hasattr(self, 'edit_name_field'):
                new_name = self.edit_name_field.get_value().strip()
                if new_name:
                    item['name'] = new_name

            if hasattr(self, 'edit_price_field') and self.price_edited_in_cart_dialog and FinancialEngine.quantize_money(new_p) != FinancialEngine.quantize_money(orig_item_price_dec):
                item['price'] = float(FinancialEngine.quantize_money(new_p))
                item['is_user_edited_price'] = True
                item['is_special_price'] = False
            elif not item.get('is_user_edited_price', False):
                self._recalculate_and_apply_special_pricing(item.get('id'))

            self.refresh_cart_screen_items()
            self.update_cart_button()
            self.edit_dialog.dismiss()

        self.btn_save_edit.bind(on_release=_save_changes)
        buttons_box = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint_y=None, height=dp(52))
        buttons_box.add_widget(self._ui_card_btn('ANNULER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), size_hint_x=0.35, height=52, on_release=lambda x: self.edit_dialog.dismiss()))
        buttons_box.add_widget(self.btn_save_edit)
        content.add_widget(buttons_box)
        _upd_colors()
        _update_calc()

        self.edit_dialog = MDDialog(title='', type='custom', content_cls=content, buttons=[], size_hint=(0.90, None), radius=[20, 20, 20, 20])
        self.edit_dialog.open()

    def validate_cart_action(self, instance=None):
        if self.is_transaction_in_progress:
            return
        now = time.time()
        if now - self._last_cart_validate_time < 1.0:
            return
        self._last_cart_validate_time = now
        if instance:
            instance.disabled = True
            Clock.schedule_once(lambda dt: setattr(instance, 'disabled', False), 1.0)

        if getattr(self, 'forced_miroir_data', None):
            if self.forced_miroir_data.get('target_doc_type') == DOC_BA:
                self.open_payment_dialog(instance)
            else:
                self._execute_forced_miroir_sync(Decimal('0.00'), '')
            return

        if self.current_mode == 'request_stock':
            self.submit_stock_request()
        else:
            self.open_payment_dialog(instance)

    def open_payment_dialog(self, x):
        now = time.time()
        if now - self._last_click_time < 1.0 or self.is_transaction_in_progress:
            return
        self._last_click_time = now

        if not self.cart:
            self._show_empty_cart_dialog('Attention', 'Le panier est vide !')
            return

        if self._is_negative_stock_enforced():
            grouped = {}
            for item in self.cart:
                pid_str = str(item.get('id', ''))
                if pid_str not in grouped:
                    grouped[pid_str] = {'item': item, 'qty': Decimal('0'), 'orig': Decimal('0')}
                grouped[pid_str]['qty'] += FinancialEngine.to_decimal(item.get('qty', 0))
                grouped[pid_str]['orig'] += FinancialEngine.to_decimal(item.get('original_server_qty', 0))

            for pid_str, g in grouped.items():
                prod_data = self._find_product_stock_data(pid_str, fallback_item=g['item'])
                if prod_data:
                    chk = self._check_stock_availability(
                        prod_data,
                        g['qty'],
                        strict_location=True,
                        check_already_total=True,
                        override_orig_qty=g['orig'],
                    )
                    if not chk['allowed']:
                        self.play_sound('error')
                        self.show_stock_insufficient_dialog(
                            g['item'].get('name', 'Article'),
                            chk['available'],
                            chk['requested'],
                            location_label=chk.get('location_label'),
                            depot_qty=chk.get('depot_qty'),
                        )
                        return

        is_invoice_mode = self.current_mode in ('invoice_sale', 'invoice_purchase', 'proforma')
        self.allow_payment_methods = self.current_mode in ('invoice_sale', 'invoice_purchase')
        total_ht, total_tva = FinancialEngine.calculate_cart_totals(self.cart, is_invoice_mode)
        self.temp_total_ht = total_ht
        self.temp_total_tva = total_tva
        base_ttc = FinancialEngine.quantize_money(total_ht + total_tva)

        valid_tot, tot_err = FinancialEngine.validate_transaction_bounds(base_ttc, 0)
        if not valid_tot:
            self.show_server_error_dialog('Montant invalide', tot_err)
            return

        if self.current_mode in ('return_sale', 'return_purchase', 'remote_return_client', 'remote_return_supplier'):
            self.process_transaction(Decimal('0.00'), base_ttc, method='')
            return

        is_zero_pay_mode = self.current_mode in ('transfer', 'proforma', 'order_purchase', 'stock_in', 'stock_out')
        ent_name = str(self.selected_entity.get('name', '')).strip() if self.selected_entity else ''
        is_comptoir = ServerProtocol.is_default_entity_name(ent_name) or not self.selected_entity or not ent_name

        if is_zero_pay_mode or is_comptoir:
            if is_zero_pay_mode:
                final_paid = Decimal('0.00')
                method_val = ''
            else:
                method_val = '' if self.current_mode in ('invoice_sale', 'invoice_purchase') else ServerProtocol.PAY_CASH
                final_paid = base_ttc
            self.process_transaction(final_paid, base_ttc, method=method_val)
            return

        self.show_details = is_invoice_mode
        if self.allow_payment_methods:
            self.payment_methods = list(ServerProtocol.PAYMENT_METHODS)
            self.current_method_index = 0
            if self.editing_payment_method:
                for idx, m in enumerate(self.payment_methods):
                    if m['value'] == self.editing_payment_method:
                        self.current_method_index = idx
                        break

        target_h = min(dp(605 if self.show_details else 550), Window.height * 0.88)
        content = MDBoxLayout(orientation='vertical', spacing=dp(9), size_hint_y=None, height=target_h, padding=[0, 0, 0, dp(2)])
        header_box = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(38), spacing=dp(8))

        title_text = 'Paiement'
        theme_col = (0.04, 0.62, 0.25, 1)
        if self.current_mode == 'remote_transfer_out':
            title_text, theme_col = "Validation d'envoi", (0.4, 0.1, 0.8, 1)
        elif self.current_mode == 'remote_transfer_in':
            title_text, theme_col = 'Validation de réception', (0.4, 0.1, 0.8, 1)

        header_box.add_widget(MDLabel(text=title_text, font_style='H6', bold=True, theme_text_color='Primary', valign='center', size_hint_x=1))
        if self.allow_payment_methods:
            class _MethodPill(MDCard):
                text = StringProperty('')

                def __init__(self, **kwargs):
                    super().__init__(**kwargs)
                    self.orientation = 'horizontal'
                    self.size_hint = (None, None)
                    self.size = (dp(168), dp(36))
                    self.radius = [10]
                    self.elevation = 0
                    self.md_bg_color = (0.90, 0.95, 1, 1)
                    self.line_color = (0.1, 0.45, 0.85, 0.45)
                    self.line_width = 1
                    self.ripple_behavior = True
                    self.padding = [dp(10), 0, dp(8), 0]
                    self.spacing = dp(6)
                    self.pos_hint = {'center_y': 0.5}

                    self.add_widget(MDIcon(icon='credit-card-outline', theme_text_color='Custom', text_color=(0.08, 0.4, 0.78, 1), font_size='17sp', size_hint_x=None, width=dp(18), pos_hint={'center_y': 0.5}))
                    self._lbl = MDLabel(text=self.text, bold=True, font_size='13sp', theme_text_color='Custom', text_color=(0.08, 0.35, 0.72, 1), halign='center', valign='middle', max_lines=1, shorten=False)
                    self.add_widget(self._lbl)
                    self.add_widget(MDIcon(icon='chevron-down', theme_text_color='Custom', text_color=(0.08, 0.4, 0.78, 1), font_size='17sp', size_hint_x=None, width=dp(18), pos_hint={'center_y': 0.5}))
                    self.bind(text=lambda inst, val: setattr(self._lbl, 'text', val))

            self.btn_payment_method = _MethodPill(
                text=self.payment_methods[self.current_method_index]['label'],
                on_release=self._cycle_payment_method,
            )
            header_box.add_widget(self.btn_payment_method)
        content.add_widget(header_box)

        total_card = MDCard(
            orientation='vertical',
            size_hint=(1, None),
            adaptive_height=True,
            radius=[14],
            md_bg_color=(0.94, 0.97, 1, 1),
            line_color=(0.76, 0.85, 0.96, 1),
            line_width=1.1,
            elevation=0,
            padding=[dp(12), dp(8)],
            spacing=dp(4),
            ripple_behavior=True,
        )
        total_card.bind(
            on_release=lambda inst: [
                setattr(self.txt_paid, 'text', f'{self.current_final_total:.2f}'),
                self._recalc_ui_totals(),
            ] if hasattr(self, 'current_final_total') else None
        )

        top_tot = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(18))
        top_tot.add_widget(MDLabel(text='MONTANT TOTAL', halign='left', font_style='Caption', bold=True, theme_text_color='Custom', text_color=(0.1, 0.4, 0.75, 1)))
        top_tot.add_widget(MDLabel(text='Toucher = tout payer', halign='right', font_style='Caption', theme_text_color='Custom', text_color=(0.35, 0.52, 0.72, 1)))
        total_card.add_widget(top_tot)

        self.lbl_final_total = MDLabel(text='', halign='center', valign='middle', font_style='H5', font_size='26sp', bold=True, theme_text_color='Custom', text_color=(0.08, 0.12, 0.18, 1), size_hint_y=None, height=dp(36))
        total_card.add_widget(self.lbl_final_total)

        if self.show_details:
            total_card.add_widget(MDSeparator(height=dp(1), color=(0.82, 0.88, 0.96, 1)))
            details_box = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(20), spacing=dp(8))
            lbl_ht = MDLabel(
                text=f'HT : {FinancialEngine.format_money(self.temp_total_ht)}',
                theme_text_color='Secondary',
                font_style='Caption',
                font_size='11.5sp',
                halign='left',
                valign='middle',
                bold=True,
                size_hint_x=0.52,
                max_lines=1,
            )
            lbl_tva = MDLabel(
                text=f'TVA : {FinancialEngine.format_money(self.temp_total_tva)}',
                theme_text_color='Custom',
                text_color=(0.8, 0.1, 0.1, 1),
                font_style='Caption',
                font_size='11.5sp',
                halign='right',
                valign='middle',
                bold=True,
                size_hint_x=0.48,
                max_lines=1,
            )

            def _fit_ht_tva(*_):
                if details_box.width <= 0:
                    return
                avail = max(dp(40), details_box.width - details_box.spacing)
                for sp_val in (11.5, 10.5, 9.5, 8.5):
                    lbl_ht.font_size = f'{sp_val}sp'
                    lbl_tva.font_size = f'{sp_val}sp'
                    lbl_ht.text_size = (None, None)
                    lbl_tva.text_size = (None, None)
                    lbl_ht.texture_update()
                    lbl_tva.texture_update()
                    if (lbl_ht.texture_size[0] + lbl_tva.texture_size[0]) <= avail:
                        break
                lbl_ht.text_size = (lbl_ht.width, None)
                lbl_tva.text_size = (lbl_tva.width, None)

            details_box.bind(width=_fit_ht_tva)
            Clock.schedule_once(_fit_ht_tva, 0)
            details_box.add_widget(lbl_ht)
            details_box.add_widget(lbl_tva)
            total_card.add_widget(details_box)

            self.lbl_timbre = MDLabel(
                text='',
                theme_text_color='Custom',
                text_color=(0.5, 0, 0.5, 1),
                font_style='Caption',
                font_size='11.5sp',
                halign='center',
                valign='middle',
                bold=True,
                size_hint_y=None,
                height=0,
                opacity=0,
                max_lines=1,
            )
            total_card.add_widget(self.lbl_timbre)
        else:
            self.lbl_timbre = MDLabel(size_hint_y=None, height=0, opacity=0)

        content.add_widget(total_card)

        default_val = f'{FinancialEngine.quantize_money(self.editing_payment_amount or 0):.2f}'
        paid_card = MDCard(
            orientation='vertical',
            size_hint=(1, None),
            height=dp(72),
            radius=[14],
            elevation=0,
            md_bg_color=(0.93, 0.99, 0.95, 1),
            line_color=(0.05, 0.62, 0.28, 1),
            line_width=1.4,
            padding=[dp(12), dp(6)],
            spacing=dp(2),
        )
        paid_card.add_widget(MDLabel(text='MONTANT VERSÉ / PAYÉ (DA)', font_style='Caption', bold=True, halign='center', theme_text_color='Custom', text_color=(0.04, 0.52, 0.22, 1), size_hint_y=None, height=dp(18)))
        paid_val_row = MDFloatLayout(size_hint_y=1)
        self.txt_paid = MDLabel(
            text=default_val,
            font_size='30sp',
            bold=True,
            halign='center',
            valign='middle',
            theme_text_color='Custom',
            text_color=(0.08, 0.1, 0.14, 1),
            pos_hint={'center_x': 0.5, 'center_y': 0.5},
        )
        btn_clr_paid = MDIconButton(
            icon='close-circle-outline',
            theme_text_color='Custom',
            text_color=(0.45, 0.52, 0.48, 1),
            icon_size='20sp',
            pos_hint={'right': 1.0, 'center_y': 0.5},
            on_release=lambda *a: [setattr(self.txt_paid, 'text', '0.00'), self._recalc_ui_totals()],
        )
        paid_val_row.add_widget(self.txt_paid)
        paid_val_row.add_widget(btn_clr_paid)
        paid_card.add_widget(paid_val_row)
        content.add_widget(paid_card)

        self.rest_card = MDCard(
            size_hint=(1, None),
            height=dp(36),
            radius=[10],
            elevation=0,
            md_bg_color=(1, 0.93, 0.93, 1),
            line_color=(0.94, 0.74, 0.74, 1),
            line_width=1,
            padding=[dp(10), 0],
        )
        self.lbl_rest = MDLabel(text='', halign='center', valign='middle', theme_text_color='Custom', font_style='Subtitle1', font_size='15.5sp', bold=True)
        self.rest_card.add_widget(self.lbl_rest)
        content.add_widget(self.rest_card)

        def _add_digit(digit: str):
            cur_txt = self.txt_paid.text
            if digit == '.':
                if '.' not in cur_txt:
                    self.txt_paid.text = '0.' if not cur_txt else f'{cur_txt}.'
            elif cur_txt in ('0', '0.00'):
                self.txt_paid.text = digit
            else:
                self.txt_paid.text = cur_txt + digit
            self._recalc_ui_totals()

        def _backspace(inst=None):
            if self.txt_paid.text and self.txt_paid.text != '0.00':
                self.txt_paid.text = self.txt_paid.text[:-1]
            if not self.txt_paid.text:
                self.txt_paid.text = '0.00'
            self._recalc_ui_totals()

        grid = MDGridLayout(cols=3, spacing=dp(8), size_hint_y=1)
        for key in ('7', '8', '9', '4', '5', '6', '1', '2', '3', '.', '0', 'DEL'):
            if key == 'DEL':
                del_card = MDCard(md_bg_color=(1, 0.93, 0.93, 1), line_color=(0.94, 0.78, 0.78, 1), line_width=1, radius=[12], elevation=0, ripple_behavior=True, on_release=_backspace)
                d_fl = MDFloatLayout()
                d_fl.add_widget(MDIcon(icon='backspace-outline', theme_text_color='Custom', text_color=(0.82, 0.14, 0.14, 1), font_size='22sp', size_hint=(None, None), size=(dp(24), dp(24)), halign='center', valign='middle', pos_hint={'center_x': 0.5, 'center_y': 0.5}))
                del_card.add_widget(d_fl)
                grid.add_widget(del_card)
            else:
                key_card = MDCard(md_bg_color=(0.96, 0.97, 0.99, 1), line_color=(0.88, 0.90, 0.94, 1), line_width=1, radius=[12], elevation=0, ripple_behavior=True, on_release=lambda x, k=key: _add_digit(k))
                key_card.add_widget(MDLabel(text=key, halign='center', valign='middle', font_size='21sp', bold=True, theme_text_color='Custom', text_color=(0.12, 0.14, 0.18, 1)))
                grid.add_widget(key_card)
        content.add_widget(grid)

        btn_valid_text = 'VALIDER'
        buttons_box = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint_y=None, height=dp(52))
        buttons_box.add_widget(self._ui_card_btn('ANNULER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), size_hint_x=0.35, height=52, on_release=lambda x: self.pay_dialog.dismiss()))
        buttons_box.add_widget(
            self._ui_card_btn(
                btn_valid_text,
                theme_col,
                icon='check-circle-outline',
                size_hint_x=0.65,
                height=52,
                font_size='16sp',
                elevation=1,
                on_release=lambda x: self.finalize_submission(self.current_final_total),
            )
        )
        content.add_widget(buttons_box)

        self.pay_dialog = MDDialog(title='', type='custom', content_cls=content, buttons=[], size_hint=(0.92, None), radius=[20, 20, 20, 20])
        self._recalc_ui_totals()
        self.pay_dialog.open()

    def _cycle_payment_method(self, instance):
        self.current_method_index = (self.current_method_index + 1) % len(self.payment_methods)
        self.btn_payment_method.text = self.payment_methods[self.current_method_index]['label']
        self._recalc_ui_totals()

    def _recalc_ui_totals(self):
        base_ttc = FinancialEngine.quantize_money(self.temp_total_ht + self.temp_total_tva)
        timbre = Decimal('0.00')
        if getattr(self, 'allow_payment_methods', False) and getattr(self, 'payment_methods', None):
            idx = getattr(self, 'current_method_index', 0)
            selected_val = self.payment_methods[idx]['value'] if idx < len(self.payment_methods) else ''
            if ServerProtocol.is_cash_payment(selected_val):
                timbre = FinancialEngine.calculate_stamp_duty(base_ttc)
                if getattr(self, 'show_details', False):
                    self.lbl_timbre.text = f'Droit de timbre : {FinancialEngine.format_money(timbre)}'
                    self.lbl_timbre.height = dp(18)
                    self.lbl_timbre.opacity = 1
                else:
                    self.lbl_timbre.text = ''
                    self.lbl_timbre.height = 0
                    self.lbl_timbre.opacity = 0
            else:
                self.lbl_timbre.text = ''
                self.lbl_timbre.height = 0
                self.lbl_timbre.opacity = 0
        else:
            self.lbl_timbre.text = ''
            self.lbl_timbre.height = 0
            self.lbl_timbre.opacity = 0

        self.current_final_total = FinancialEngine.quantize_money(base_ttc + timbre)
        self.lbl_final_total.text = FinancialEngine.format_money(self.current_final_total)
        paid = FinancialEngine.to_decimal(self.txt_paid.text or '0')
        diff = FinancialEngine.quantize_money(self.current_final_total - paid)
        if diff > 0:
            self.lbl_rest.text = f'RESTE : {FinancialEngine.format_money(diff)}'
            self.lbl_rest.text_color = (0.82, 0.1, 0.1, 1)
            if hasattr(self, 'rest_card'):
                self.rest_card.md_bg_color = (1, 0.93, 0.93, 1)
                self.rest_card.line_color = (0.94, 0.74, 0.74, 1)
        elif diff == 0:
            self.lbl_rest.text = 'RESTE : 0,00 DA'
            self.lbl_rest.text_color = (0.04, 0.56, 0.22, 1)
            if hasattr(self, 'rest_card'):
                self.rest_card.md_bg_color = (0.90, 0.98, 0.92, 1)
                self.rest_card.line_color = (0.68, 0.88, 0.74, 1)
        else:
            self.lbl_rest.text = f'RENDU / AVANCE : {FinancialEngine.format_money(abs(diff))}'
            self.lbl_rest.text_color = (0.04, 0.56, 0.22, 1)
            if hasattr(self, 'rest_card'):
                self.rest_card.md_bg_color = (0.90, 0.98, 0.92, 1)
                self.rest_card.line_color = (0.68, 0.88, 0.74, 1)

    def finalize_submission(self, total_amount: Decimal):
        now = time.time()
        if now - self._last_click_time_pay < 1.0 or self.is_transaction_in_progress:
            return
        self._last_click_time_pay = now
        self.is_transaction_in_progress = True

        payment_method = ''
        if self.current_mode in ('invoice_sale', 'invoice_purchase', 'remote_transfer_out', 'remote_transfer_in'):
            if getattr(self, 'payment_methods', None):
                idx = getattr(self, 'current_method_index', 0)
                if idx < len(self.payment_methods):
                    payment_method = self.payment_methods[idx]['value']

        paid_amount = Decimal('0.00') if self.current_mode == 'transfer' else FinancialEngine.quantize_money(self.txt_paid.text or '0')
        valid, err_msg = FinancialEngine.validate_transaction_bounds(total_amount, paid_amount)
        if not valid:
            self.is_transaction_in_progress = False
            self.show_server_error_dialog('Montant invalide', err_msg)
            return

        if self.current_mode != 'transfer':
            if paid_amount < total_amount and self.current_mode not in ('remote_transfer_out', 'remote_transfer_in'):
                self.is_transaction_in_progress = False
                if self.pay_dialog:
                    self.pay_dialog.dismiss()
                    self.pay_dialog = None
                self.show_credit_warning(paid_amount, total_amount, total_amount - paid_amount)
                return
            if paid_amount > total_amount and self.current_mode not in ('return_sale', 'return_purchase'):
                self.is_transaction_in_progress = False
                if self.pay_dialog:
                    self.pay_dialog.dismiss()
                    self.pay_dialog = None
                self.show_overpayment_dialog(paid_amount, total_amount, paid_amount - total_amount)
                return

        if getattr(self, 'forced_miroir_data', None):
            self.is_transaction_in_progress = False
            if self.pay_dialog:
                self.pay_dialog.dismiss()
                self.pay_dialog = None
            Clock.schedule_once(lambda dt: self._execute_forced_miroir_sync(paid_amount, payment_method), 0.1)
            return

        if self.pay_dialog:
            self.pay_dialog.dismiss()
            self.pay_dialog = None

        def _trigger(dt):
            self.is_transaction_in_progress = False
            if self.current_mode in ('remote_transfer_out', 'remote_transfer_in'):
                self.submit_remote_transfer(paid_amount, payment_method)
            else:
                self.process_transaction(paid_amount, total_amount, method=payment_method)

        Clock.schedule_once(_trigger, 0.1)

    def show_overpayment_dialog(self, paid: Decimal, total: Decimal, excess: Decimal):
        content = MDBoxLayout(orientation='vertical', size_hint_y=None, adaptive_height=True, spacing=dp(12), padding=[0, 0, 0, dp(2)])
        badge = self._ui_icon_pill('cash-plus', (0.90, 0.98, 0.92, 1), (0.04, 0.62, 0.25, 1), size_dp=56, radius=28, icon_size='30sp')
        badge.pos_hint = {'center_x': 0.5}
        content.add_widget(badge)
        content.add_widget(MDLabel(text="Création d'une avance", halign='center', font_style='H6', bold=True, theme_text_color='Primary', size_hint_y=None, height=dp(28)))

        summary_card = MDCard(orientation='vertical', size_hint=(1, None), adaptive_height=True, radius=[12], elevation=0, md_bg_color=(0.96, 0.97, 0.99, 1), line_color=(0.88, 0.90, 0.94, 1), line_width=1, padding=[dp(14), dp(10)], spacing=dp(6))

        def _sum_row(lbl_txt: str, val_txt: str, val_col=(0.1, 0.12, 0.16, 1), lbl_col=(0.42, 0.46, 0.52, 1), is_bold: bool = False):
            r = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(22))
            r.add_widget(MDLabel(text=lbl_txt, font_style='Body2', bold=is_bold, theme_text_color='Custom', text_color=lbl_col, halign='left', valign='middle', size_hint_x=0.52))
            r.add_widget(MDLabel(text=val_txt, font_style='Body2', bold=True, theme_text_color='Custom', text_color=val_col, halign='right', valign='middle', size_hint_x=0.48))
            return r

        summary_card.add_widget(_sum_row('Montant saisi :', FinancialEngine.format_money(paid)))
        summary_card.add_widget(_sum_row('Total document :', FinancialEngine.format_money(total)))
        summary_card.add_widget(MDSeparator(height=dp(1), color=(0.86, 0.88, 0.92, 1)))
        summary_card.add_widget(_sum_row('Excédent (Avance) :', f'+ {FinancialEngine.format_money(excess)}', val_col=(0.04, 0.58, 0.22, 1), lbl_col=(0.04, 0.58, 0.22, 1), is_bold=True))
        content.add_widget(summary_card)

        msg_text = (
            "L'excédent sera déduit du solde."
            if self.current_mode in ('return_sale', 'return_purchase')
            else "L'excédent sera enregistré comme une opération séparée (AVANCE / VERSEMENT)."
        )
        note_card = MDCard(orientation='vertical', size_hint=(1, None), adaptive_height=True, radius=[10], elevation=0, md_bg_color=(0.91, 0.98, 0.93, 1), line_color=(0.72, 0.88, 0.76, 1), line_width=1, padding=[dp(12), dp(8)])
        note_card.add_widget(self._ui_wrap_label(msg_text, font_style='Caption', halign='center', bold=True, theme_color='Custom', text_color=(0.06, 0.45, 0.2, 1), min_h=20))
        content.add_widget(note_card)

        def _confirm(x):
            self.overpay_dialog.dismiss()
            method = ''
            if getattr(self, 'payment_methods', None):
                idx = getattr(self, 'current_method_index', 0)
                if idx < len(self.payment_methods):
                    method = self.payment_methods[idx]['value']
            if self.current_mode in ('remote_transfer_out', 'remote_transfer_in'):
                self.submit_remote_transfer(paid, method)
            else:
                self.process_transaction(paid, total, method=method)

        btns = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint=(1, None), height=dp(48), padding=[0, dp(2), 0, 0])
        btns.add_widget(self._ui_card_btn('CORRIGER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), size_hint_x=0.42, on_release=lambda x: [self.overpay_dialog.dismiss(), self.open_payment_dialog(None)]))
        btns.add_widget(self._ui_card_btn('CONFIRMER', (0.04, 0.62, 0.25, 1), icon='check-circle-outline', size_hint_x=0.58, elevation=1, on_release=_confirm))
        content.add_widget(btns)

        self.overpay_dialog = MDDialog(title='', type='custom', content_cls=content, size_hint=(0.90, None), radius=[20, 20, 20, 20], buttons=[])
        self.overpay_dialog.open()

    def show_credit_warning(self, paid: Decimal, total: Decimal, remaining: Decimal):
        content = MDBoxLayout(orientation='vertical', size_hint_y=None, adaptive_height=True, spacing=dp(12), padding=[0, 0, 0, dp(2)])
        badge = self._ui_icon_pill('alert-circle-outline', (1, 0.92, 0.92, 1), (0.82, 0.12, 0.12, 1), size_dp=56, radius=28, icon_size='30sp')
        badge.pos_hint = {'center_x': 0.5}
        content.add_widget(badge)
        content.add_widget(MDLabel(text='Attention : Crédit / Dette', halign='center', font_style='H6', bold=True, theme_text_color='Custom', text_color=(0.78, 0.12, 0.12, 1), size_hint_y=None, height=dp(28)))

        summary_card = MDCard(orientation='vertical', size_hint=(1, None), adaptive_height=True, radius=[12], elevation=0, md_bg_color=(0.96, 0.97, 0.99, 1), line_color=(0.88, 0.90, 0.94, 1), line_width=1, padding=[dp(14), dp(10)], spacing=dp(6))

        def _sum_row(lbl_txt: str, val_txt: str, val_col=(0.1, 0.12, 0.16, 1), lbl_col=(0.42, 0.46, 0.52, 1), is_bold: bool = False):
            r = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(22))
            r.add_widget(MDLabel(text=lbl_txt, font_style='Body2', bold=is_bold, theme_text_color='Custom', text_color=lbl_col, halign='left', valign='middle', size_hint_x=0.50))
            r.add_widget(MDLabel(text=val_txt, font_style='Body2', bold=True, theme_text_color='Custom', text_color=val_col, halign='right', valign='middle', size_hint_x=0.50))
            return r

        summary_card.add_widget(_sum_row('Montant saisi :', FinancialEngine.format_money(paid)))
        summary_card.add_widget(_sum_row('Total document :', FinancialEngine.format_money(total)))
        summary_card.add_widget(MDSeparator(height=dp(1), color=(0.86, 0.88, 0.92, 1)))
        summary_card.add_widget(_sum_row('Reste en Crédit :', FinancialEngine.format_money(remaining), val_col=(0.82, 0.1, 0.1, 1), lbl_col=(0.82, 0.1, 0.1, 1), is_bold=True))
        content.add_widget(summary_card)

        msg_text = (
            f'Vous rendez {FinancialEngine.format_money(paid)}. Le reste ({FinancialEngine.format_money(remaining)}) sera déduit de la dette du tiers.'
            if self.current_mode in ('return_sale', 'return_purchase')
            else 'Le montant versé est insuffisant. Le reste sera enregistré comme CRÉDIT (Dette).'
        )
        note_card = MDCard(orientation='vertical', size_hint=(1, None), adaptive_height=True, radius=[10], elevation=0, md_bg_color=(1, 0.94, 0.94, 1), line_color=(0.94, 0.76, 0.76, 1), line_width=1, padding=[dp(12), dp(8)])
        note_card.add_widget(self._ui_wrap_label(msg_text, font_style='Caption', halign='center', bold=True, theme_color='Custom', text_color=(0.75, 0.12, 0.12, 1), min_h=20))
        content.add_widget(note_card)

        def _confirm(x):
            self.debt_dialog.dismiss()
            method = ''
            if getattr(self, 'payment_methods', None):
                idx = getattr(self, 'current_method_index', 0)
                if idx < len(self.payment_methods):
                    method = self.payment_methods[idx]['value']
            if self.current_mode in ('remote_transfer_out', 'remote_transfer_in'):
                self.submit_remote_transfer(paid, method)
            else:
                self.process_transaction(paid, total, method=method)

        btns = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint=(1, None), height=dp(48), padding=[0, dp(2), 0, 0])
        btns.add_widget(self._ui_card_btn('ANNULER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), size_hint_x=0.42, on_release=lambda x: self.debt_dialog.dismiss()))
        btns.add_widget(self._ui_card_btn('CONFIRMER', (0.82, 0.12, 0.12, 1), icon='check-circle-outline', size_hint_x=0.58, elevation=1, on_release=_confirm))
        content.add_widget(btns)

        self.debt_dialog = MDDialog(title='', type='custom', content_cls=content, size_hint=(0.90, None), radius=[20, 20, 20, 20], buttons=[])
        self.debt_dialog.open()

    def process_transaction(self, paid_amount, total_amount, method: str = ''):
        if self.current_mode in ('remote_transfer_out', 'remote_transfer_in', 'remote_return_client', 'remote_return_supplier'):
            self.submit_remote_transfer(paid_amount, method or '')
            return
        if self.is_transaction_in_progress:
            return

        if self.current_mode == 'transfer':
            source_loc = self.selected_location
            error_msgs = []
            for item in self.cart:
                qty_needed = FinancialEngine.to_decimal(item.get('qty', 0))
                orig_prod = self._find_product_stock_data(item.get('id'), fallback_item=item)
                if orig_prod:
                    if self.user_sales_mode == LOC_TRUCK:
                        stock_val = FinancialEngine.to_decimal(orig_prod.get('stock_store', 0) if source_loc == LOC_STORE else orig_prod.get('stock', 0))
                    else:
                        stock_val = FinancialEngine.to_decimal(orig_prod.get('stock_store', 0) if source_loc == LOC_STORE else orig_prod.get('stock_warehouse', 0))
                    if stock_val > UNLIMITED_STOCK_THRESHOLD and qty_needed > stock_val:
                        error_msgs.append(f"- {self.fix_text(item.get('name', 'Article'))} : Disp {FinancialEngine.format_qty(stock_val)} | Req {FinancialEngine.format_qty(qty_needed)}")
            if error_msgs:
                self.notify('Stock insuffisant pour le transfert.', 'error')
                src_lbl = 'VAN' if (self.user_sales_mode == LOC_TRUCK and source_loc != LOC_STORE) else ('Magasin' if source_loc == LOC_STORE else 'Dépôt')
                self.show_server_error_dialog('Erreur de stock', f'Stock insuffisant dans la source ({src_lbl}) :\n\n' + '\n'.join(error_msgs))
                return

        self.is_transaction_in_progress = True
        try:
            doc_type_map = {
                'sale': DOC_BV,
                'purchase': DOC_BA,
                'return_sale': DOC_RC,
                'return_purchase': DOC_RF,
                'transfer': DOC_TR,
                'invoice_sale': DOC_FC,
                'invoice_purchase': DOC_FF,
                'proforma': DOC_FP,
                'order_purchase': DOC_DP,
                'stock_in': DOC_BE,
                'stock_out': DOC_BS,
            }
            doc_type = doc_type_map.get(self.current_mode, DOC_BV)
            if self.original_doc_type == DOC_BI and self.current_mode == 'purchase':
                doc_type = DOC_BI

            is_invoice = doc_type in (DOC_FC, DOC_FF, DOC_FP)
            calc_ht, calc_tva = FinancialEngine.calculate_cart_totals(self.cart, is_invoice)
            base_ttc = FinancialEngine.quantize_money(calc_ht + calc_tva)

            ent_name = str(self.selected_entity.get('name', '')).strip() if self.selected_entity else ''
            is_comptoir = ServerProtocol.is_default_entity_name(ent_name) or not self.selected_entity or not ent_name

            timbre_amount = Decimal('0.00')
            method_val = method or ''
            if doc_type in (DOC_FC, DOC_FF) and is_comptoir:
                method_val = ''
                timbre_amount = Decimal('0.00')
            elif doc_type in (DOC_FC, DOC_FF):
                if not method_val and getattr(self, 'payment_methods', None):
                    idx = getattr(self, 'current_method_index', 0)
                    if idx < len(self.payment_methods):
                        method_val = self.payment_methods[idx]['value']
                if ServerProtocol.is_cash_payment(method_val):
                    timbre_amount = FinancialEngine.calculate_stamp_duty(base_ttc)

            real_total = FinancialEngine.quantize_money(base_ttc + timbre_amount)
            paid_dec = FinancialEngine.quantize_money(paid_amount)
            valid_bounds, bounds_err = FinancialEngine.validate_transaction_bounds(real_total, paid_dec)
            if not valid_bounds:
                self.is_transaction_in_progress = False
                self.show_server_error_dialog('Montant hors limites', bounds_err)
                return

            excess_amount = Decimal('0.00')
            invoice_paid = paid_dec
            if self.current_mode in ('sale', 'purchase', 'invoice_sale', 'invoice_purchase') and paid_dec > real_total:
                excess_amount = FinancialEngine.quantize_money(paid_dec - real_total)
                invoice_paid = real_total

            ent_id = self.selected_entity['id'] if self.selected_entity else None
            payment_info = {
                'amount': float(invoice_paid),
                'total': float(real_total),
                'method': method_val,
                'timbre': float(timbre_amount),
            }

            excess_data = None
            if excess_amount > 0 and ent_id:
                p_type = 'supplier_pay' if ('purchase' in self.current_mode or 'supplier' in self.current_mode) else 'client_pay'
                custom_lbl = 'Règlement' if p_type == 'supplier_pay' else 'Versement'
                excess_data = {
                    'entity_id': ent_id,
                    'amount': float(excess_amount),
                    'type': p_type,
                    'custom_label': custom_lbl,
                    'user_name': self.current_user_name,
                    'note': custom_lbl,
                    'is_simple_payment': True,
                    'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                }

            server_id_to_update = None
            if self.editing_transaction_key == 'SERVER_EDIT_MODE':
                server_id_to_update = self.current_editing_server_id
            elif self.editing_transaction_key and self.offline_store.exists(self.editing_transaction_key):
                old_item = self.offline_store.get(self.editing_transaction_key)
                if old_item.get('synced') and old_item.get('order_data', {}).get('server_id'):
                    server_id_to_update = old_item['order_data']['server_id']

            final_timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            if server_id_to_update and self.current_editing_date:
                final_timestamp = str(self.current_editing_date).split('.')[0]

            print_on_server = self.store.get('printer_config').get('auto_server', False) if self.store.exists('printer_config') else False
            purchase_loc_payload = self.selected_location
            if doc_type == DOC_TR and self.user_sales_mode == LOC_TRUCK and self.selected_location == LOC_WAREHOUSE:
                purchase_loc_payload = 'unload'

            data = {
                'doc_type': doc_type,
                'items': self.cart,
                'user_name': self.current_user_name,
                'timestamp': final_timestamp,
                'purchase_location': purchase_loc_payload,
                'entity_id': ent_id,
                'payment_info': payment_info,
                'server_id': server_id_to_update,
                'print_on_server': print_on_server,
            }
            if ent_id is None and not is_comptoir and ent_name and doc_type != DOC_TR:
                data['entity_name'] = ent_name

            def _finalize_ok():
                edit_ctx = getattr(self, '_edit_return_context', None)
                self._edit_return_context = None
                self.is_transaction_in_progress = False
                self.current_editing_server_id = None
                self.editing_payment_amount = None
                self.current_editing_date = None
                self.original_doc_type = None
                self._maybe_print_bt_receipt(data)
                self.fetch_dashboard_stats()
                self.fetch_admin_stats()
                self.notify('Succès (Facture + Excédent) ✅' if excess_amount > 0 else 'Opération enregistrée ✅', 'success')
                self.cart = []
                self.selected_entity = None
                self.selected_location = LOC_STORE
                self.update_cart_button()
                self.go_back()
                if edit_ctx:
                    self._reopen_after_edit(edit_ctx, data.get('server_id'), data)

            def _save_offline_fallback():
                self._edit_return_context = None
                self.is_transaction_in_progress = False
                self.current_editing_server_id = None
                self.editing_payment_amount = None
                self.current_editing_date = None
                self.original_doc_type = None
                self.save_offline_and_ui(data)
                if excess_data:
                    self.save_to_history(excess_data, synced=False)
                    self.update_local_entity_balance(excess_data['entity_id'], -float(excess_amount))

            if self.is_server_reachable:
                def _on_success(req, res):
                    if isinstance(res, dict) and res.get('status') == 'error':
                        self.is_transaction_in_progress = False
                        self.show_server_error_dialog('Opération refusée', ServerProtocol.translate_server_error_fr(res.get('message', '')))
                        return
                    if isinstance(res, dict):
                        if res.get('server_id'):
                            data['server_id'] = res['server_id']
                        if res.get('invoice_number'):
                            data['invoice_number'] = res['invoice_number']
                    self.save_to_history(data, synced=True)
                    if excess_data:
                        def _on_ex_ok(r2, s2):
                            if isinstance(s2, dict) and s2.get('server_id'):
                                excess_data['server_id'] = s2['server_id']
                            self.save_to_history(excess_data, synced=True)
                            self.fetch_entities('supplier' if excess_data['type'] == 'supplier_pay' else 'account')
                            _finalize_ok()

                        def _on_ex_fail(r2, e2):
                            is_biz, msg = ApiClient.extract_error_message(r2, e2)
                            if is_biz:
                                self.show_server_error_dialog('Excédent refusé', msg)
                            else:
                                self.save_to_history(excess_data, synced=False)
                            _finalize_ok()

                        UrlRequest(
                            f'{self.api_base}/api/submit_payment',
                            req_body=json.dumps(excess_data),
                            method='POST',
                            on_success=_on_ex_ok,
                            on_failure=_on_ex_fail,
                            on_error=_on_ex_fail,
                        )
                    else:
                        _finalize_ok()

                def _on_failure(req, err):
                    is_biz, msg = ApiClient.extract_error_message(req, err)
                    if is_biz:
                        self.is_transaction_in_progress = False
                        self.show_server_error_dialog('Opération refusée par le serveur', msg)
                    else:
                        _save_offline_fallback()

                def _on_error(req, err):
                    _save_offline_fallback()

                UrlRequest(
                    f'{self.api_base}/api/submit_order',
                    req_body=json.dumps(data),
                    method='POST',
                    on_success=_on_success,
                    on_failure=_on_failure,
                    on_error=_on_error,
                    timeout=10,
                )
            else:
                _save_offline_fallback()
        except Exception as exc:
            self.is_transaction_in_progress = False
            self.notify(f'Erreur interne : {exc}', 'error')

    def _bind_bt_print_button(self, btn_imp, print_data: dict, items_count: int = 0, default_label: str = 'IMP 80mm'):
        def _apply_print_btn_ui(frozen: bool, secs: int = 0):
            if frozen:
                btn_imp.disabled = True
                btn_imp.md_bg_color = (0.58, 0.64, 0.72, 1)
                if getattr(btn_imp, '_lbl', None):
                    btn_imp._lbl.text = f'PATIENTE ({max(1, secs)}s)'
                if getattr(btn_imp, '_ico', None):
                    btn_imp._ico.icon = 'timer-sand'
            else:
                btn_imp.disabled = False
                btn_imp.md_bg_color = (0.08, 0.45, 0.82, 1)
                if getattr(btn_imp, '_lbl', None):
                    btn_imp._lbl.text = default_label
                if getattr(btn_imp, '_ico', None):
                    btn_imp._ico.icon = 'printer'

        def _sync_print_btn_state(dt=0):
            dlg_ref = getattr(self, 'srv_dialog', None)
            if not btn_imp.parent or (dlg_ref is not None and not dlg_ref.parent):
                return
            rem = getattr(self, '_print_cooldown_until', 0.0) - time.monotonic()
            if getattr(self, '_is_printing_bt', False) or rem > 0:
                _apply_print_btn_ui(True, int(math.ceil(rem)) if rem > 0 else 1)
                Clock.schedule_once(_sync_print_btn_state, 0.25)
            else:
                _apply_print_btn_ui(False)

        def _on_print_tap(inst):
            now_m = time.monotonic()
            if btn_imp.disabled or getattr(self, '_is_printing_bt', False) or now_m < getattr(self, '_print_cooldown_until', 0.0):
                return

            if platform != 'android' or BluetoothAdapter is None:
                self._show_printer_error_dialog(
                    'Impression non disponible',
                    "L'impression Bluetooth 80 mm est disponible uniquement sur appareil Android.",
                    icon='printer-off-outline',
                )
                return

            conf = self.store.get('printer_config') if self.store and self.store.exists('printer_config') else {}
            mac = str(conf.get('mac', '') or '').strip()
            if not mac:
                self._show_printer_error_dialog(
                    'Aucune imprimante liée',
                    "Aucune imprimante Bluetooth n'est configurée.\n\nVeuillez choisir votre imprimante dans la liste.",
                    icon='printer-alert',
                    offer_select=True,
                )
                return

            try:
                adapter = BluetoothAdapter.getDefaultAdapter()
                if not adapter or not adapter.isEnabled():
                    self._show_printer_error_dialog(
                        'Bluetooth désactivé',
                        "Le Bluetooth du téléphone est éteint.\n\nVeuillez activer le Bluetooth puis réessayer.",
                        icon='bluetooth-off',
                    )
                    return
                try:
                    paired_macs = {str(d.getAddress() or '').strip().upper() for d in adapter.getBondedDevices().toArray()}
                except Exception as perm_exc:
                    if 'permission' in str(perm_exc).lower() or 'security' in str(perm_exc).lower():
                        self._show_printer_error_dialog(
                            'Permission Bluetooth requise',
                            "L'application n'a pas l'autorisation d'accéder au Bluetooth.\n\nVeuillez autoriser « Appareils à proximité » dans les paramètres Android.",
                            icon='shield-alert-outline',
                        )
                        return
                    paired_macs = set()

                if paired_macs and mac.upper() not in paired_macs:
                    self._show_printer_error_dialog(
                        'Imprimante non appairée',
                        "L'imprimante configurée n'est plus associée à ce téléphone.\n\nVeuillez l'appairer ou choisir une autre imprimante.",
                        icon='printer-off-outline',
                        offer_select=True,
                    )
                    return
            except Exception as exc:
                self._show_printer_error_dialog(
                    'Erreur Bluetooth',
                    f"Impossible d'accéder au Bluetooth :\n{exc}",
                    icon='bluetooth-off',
                )
                return

            smart_dur = max(4.5, 4.0 + items_count * 0.65)
            self._print_cooldown_until = now_m + smart_dur
            _apply_print_btn_ui(True, int(math.ceil(smart_dur)))
            Clock.schedule_once(_sync_print_btn_state, 0.25)
            if getattr(self, '_print_lock', None) is None:
                self._print_lock = threading.Lock()
            threading.Thread(target=self.print_ticket_bluetooth, args=(print_data, True), daemon=True).start()

        btn_imp.bind(on_release=_on_print_tap)
        rem_cd = getattr(self, '_print_cooldown_until', 0.0) - time.monotonic()
        if getattr(self, '_is_printing_bt', False) or rem_cd > 0:
            _apply_print_btn_ui(True, int(math.ceil(rem_cd)) if rem_cd > 0 else 1)
            Clock.schedule_once(_sync_print_btn_state, 0.25)

    def _maybe_print_bt_receipt(self, data: dict):
        if data.get('is_expense'):
            return
        doc_type = str(data.get('doc_type', '')).strip().upper()
        if doc_type in (DOC_FC, DOC_FP, DOC_FF, DOC_DP, DOC_BI, DOC_BE, DOC_BS, DOC_DS):
            return
        printable_modes = ('sale', 'purchase', 'return_sale', 'return_purchase', 'transfer')
        if self.current_mode not in printable_modes and not data.get('is_simple_payment'):
            return
        if self.store.exists('printer_config'):
            conf = self.store.get('printer_config')
            if conf.get('auto', False) and conf.get('mac', ''):
                if getattr(self, '_print_lock', None) is None:
                    self._print_lock = threading.Lock()
                smart_dur = max(4.5, 4.0 + len(data.get('items') or []) * 0.65)
                self._print_cooldown_until = max(getattr(self, '_print_cooldown_until', 0.0), time.monotonic() + smart_dur)
                threading.Thread(target=self.print_ticket_bluetooth, args=(data,), daemon=True).start()

    def save_offline_and_ui(self, data: dict):
        self.save_to_history(data, synced=False)
        self._maybe_print_bt_receipt(data)
        try:
            doc_type = data.get('doc_type', DOC_BV)
            if doc_type not in (DOC_TR, DOC_FP, DOC_DP, DOC_BI, DOC_BE, DOC_BS) and data.get('entity_id'):
                is_invoice = doc_type in (DOC_FC, DOC_FF)
                ht, tva = FinancialEngine.calculate_cart_totals(data.get('items', []), is_invoice)
                timbre = FinancialEngine.to_decimal(data.get('payment_info', {}).get('timbre', 0)) if is_invoice else Decimal('0')
                total_amt = ht + tva + timbre
                sign = Decimal('-1') if doc_type in (DOC_RC, DOC_RF) else Decimal('1')
                paid_amt = FinancialEngine.to_decimal(data.get('payment_info', {}).get('amount', 0))
                net_change = FinancialEngine.quantize_money((total_amt * sign) - paid_amt)
                self.update_local_entity_balance(data['entity_id'], float(net_change))
        except Exception:
            pass
        self.cart = []
        self.selected_entity = None
        self.selected_location = LOC_STORE
        self.update_cart_button()
        self.go_back()

    def submit_stock_request(self, instance=None):
        if not self.cart:
            self.notify('Le panier est vide !', 'error')
            return
        if self.is_transaction_in_progress:
            return
        self.is_transaction_in_progress = True
        self.notify('Envoi de la demande...', 'info')
        items_payload = [{'id': item['id'], 'qty': float(FinancialEngine.quantize_qty(item['qty'])), 'name': item['name'], 'barcode': item.get('barcode', '')} for item in self.cart]
        payload = {
            'user_name': self.current_user_name,
            'items': items_payload,
            'notes': 'Demande mobile',
            'doc_type': DOC_DS,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        }

        def _save_offline():
            self.is_transaction_in_progress = False
            key_name = f'{int(time.time())}_{random.randint(1000, 9999)}_{DOC_DS}'
            self.offline_store.put(key_name, order_data=payload, synced=False, sync_timestamp=0)
            self.cart = []
            self.update_cart_button()
            self.notify('Hors ligne : demande sauvegardée localement.', 'warning')
            self.go_back()
            self._reset_notification_state(0)

        if not self.is_server_reachable:
            _save_offline()
            return

        def _on_success(req, res):
            self.is_transaction_in_progress = False
            if isinstance(res, dict) and res.get('status') == 'success':
                self.cart = []
                self.update_cart_button()
                self.notify(f"Demande envoyée (N° {res.get('request_id')}) ✅", 'success')
                self.go_back()
            else:
                msg = ServerProtocol.translate_server_error_fr(res.get('message', '') if isinstance(res, dict) else '')
                self.show_server_error_dialog('Demande refusée', msg)

        def _on_failure(req, err):
            is_biz, msg = ApiClient.extract_error_message(req, err)
            if is_biz:
                self.is_transaction_in_progress = False
                self.show_server_error_dialog('Demande refusée', msg)
            else:
                _save_offline()

        UrlRequest(
            f'{self.api_base}/api/submit_driver_request',
            req_body=json.dumps(payload),
            method='POST',
            on_success=_on_success,
            on_failure=_on_failure,
            on_error=lambda r, e: _save_offline(),
            timeout=10,
        )

    def open_add_expense_dialog(self, edit_data=None):
        if getattr(self, 'expense_dialog', None):
            try:
                self.expense_dialog.dismiss()
            except Exception:
                pass
        Window.release_all_keyboards()

        self.editing_expense_id = edit_data['id'] if edit_data else None
        is_edit = edit_data is not None
        init_cat = edit_data['category'] if is_edit else 'Autre'
        self._exp_raw_category = init_cat
        cat_st = get_expense_style(init_cat)
        init_amt = FinancialEngine.format_qty(edit_data['amount']) if is_edit else '0.00'
        self._exp_reset_mode = True

        target_h = min(dp(595), Window.height * 0.90)
        content = MDBoxLayout(
            orientation='vertical',
            spacing=dp(8),
            size_hint_y=None,
            height=target_h,
            padding=[0, 0, 0, dp(2)],
        )

        content.add_widget(
            MDLabel(
                text='Modifier la dépense' if is_edit else 'Nouvelle Dépense',
                font_style='H6',
                bold=True,
                theme_text_color='Primary',
                halign='center',
                valign='center',
                size_hint_y=None,
                height=dp(28),
            )
        )

        amt_card = MDCard(
            orientation='vertical',
            size_hint=(1, None),
            height=dp(74),
            radius=[14],
            elevation=0,
            md_bg_color=(1, 0.96, 0.96, 1),
            line_color=(0.85, 0.18, 0.18, 1),
            line_width=1.4,
            padding=[dp(12), dp(6)],
            spacing=dp(2),
        )
        amt_card.add_widget(
            MDLabel(
                text='MONTANT DE LA DÉPENSE (DA)',
                font_style='Caption',
                bold=True,
                halign='center',
                theme_text_color='Custom',
                text_color=(0.78, 0.14, 0.14, 1),
                size_hint_y=None,
                height=dp(16),
            )
        )
        amt_row = MDFloatLayout(size_hint_y=1)
        self.expense_amount_field = MDLabel(
            text=init_amt,
            font_size='30sp',
            bold=True,
            halign='center',
            valign='middle',
            theme_text_color='Custom',
            text_color=(0.1, 0.12, 0.16, 1) if is_edit else (0.55, 0.58, 0.64, 1),
            pos_hint={'center_x': 0.5, 'center_y': 0.5},
        )

        def _clear_exp_amount(*_):
            self._exp_reset_mode = True
            self.expense_amount_field.text = '0.00'
            self.expense_amount_field.text_color = (0.55, 0.58, 0.64, 1)

        amt_row.add_widget(self.expense_amount_field)
        amt_row.add_widget(
            MDIconButton(
                icon='close-circle-outline',
                theme_text_color='Custom',
                text_color=(0.62, 0.42, 0.42, 1),
                icon_size='20sp',
                pos_hint={'right': 1.0, 'center_y': 0.5},
                on_release=_clear_exp_amount,
            )
        )
        amt_card.add_widget(amt_row)
        content.add_widget(amt_card)

        cat_icon = MDIcon(
            icon=cat_st['icon'],
            theme_text_color='Custom',
            text_color=cat_st['color'],
            font_size='20sp',
            size_hint=(None, None),
            size=(dp(22), dp(22)),
            pos_hint={'center_y': 0.5},
        )
        self.expense_cat_field = MDLabel(
            text=self.fix_text(init_cat),
            font_name='ArabicFont',
            font_style='Subtitle2',
            bold=True,
            theme_text_color='Primary',
            halign='left',
            valign='middle',
            shorten=True,
            shorten_from='right',
            pos_hint={'center_y': 0.5},
        )

        def _set_exp_cat(val: str):
            st = get_expense_style(val)
            self._exp_raw_category = val
            self.expense_cat_field.text = self.fix_text(val)
            cat_icon.icon = st['icon']
            cat_icon.text_color = st['color']
            cat_card.md_bg_color = st['bg']
            cat_card.line_color = (st['color'][0], st['color'][1], st['color'][2], 0.35)

        def _open_cat_picker(*args):
            if hasattr(self, 'expense_desc_field'):
                self.expense_desc_field.focus = False
            Window.release_all_keyboards()
            if getattr(self, 'exp_cat_dialog', None):
                try:
                    self.exp_cat_dialog.dismiss()
                except Exception:
                    pass
            options = [
                {
                    'label': self.fix_text(c),
                    'code': c,
                    'icon': get_expense_style(c)['icon'],
                    'color': get_expense_style(c)['color'],
                }
                for c in EXPENSE_CATEGORIES
            ]
            self.exp_cat_dialog = self._ui_filter_menu('Catégorie de dépense', options, getattr(self, '_exp_raw_category', init_cat), _set_exp_cat)

        cat_card = MDCard(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(46),
            radius=[12],
            elevation=0,
            md_bg_color=cat_st['bg'],
            line_color=(cat_st['color'][0], cat_st['color'][1], cat_st['color'][2], 0.35),
            line_width=1,
            padding=[dp(12), 0, dp(10), 0],
            spacing=dp(10),
            ripple_behavior=True,
            on_release=_open_cat_picker,
        )
        cat_card.add_widget(cat_icon)
        cat_card.add_widget(self.expense_cat_field)
        cat_card.add_widget(MDIcon(icon='chevron-down', theme_text_color='Secondary', font_size='21sp', size_hint_x=None, width=dp(22), pos_hint={'center_y': 0.5}))
        content.add_widget(cat_card)

        desc_card = MDCard(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(52),
            radius=[12],
            elevation=0,
            md_bg_color=(0.96, 0.97, 0.99, 1),
            line_color=(0.86, 0.88, 0.93, 1),
            line_width=1,
            padding=[dp(12), dp(2), dp(8), dp(2)],
            spacing=dp(8),
        )
        self.expense_desc_field = SmartTextField(
            hint_text='Détails / Note (optionnel)',
            text=edit_data['description'] if is_edit else '',
            mode='line',
            active_line=False,
            line_color_normal=(0, 0, 0, 0),
            line_color_focus=(0, 0, 0, 0),
            icon_right='note-text-outline',
            pos_hint={'center_y': 0.5},
        )
        if is_edit:
            self.expense_desc_field.set_raw_value(edit_data['description'])
        desc_card.add_widget(self.expense_desc_field)
        content.add_widget(desc_card)

        def _digit(d: str):
            if getattr(self, 'expense_desc_field', None) and self.expense_desc_field.focus:
                self.expense_desc_field.focus = False
                Window.release_all_keyboards()
            cur = self.expense_amount_field.text
            if self._exp_reset_mode:
                self.expense_amount_field.text = '0.' if d == '.' else d
                self._exp_reset_mode = False
            elif d == '.':
                if '.' not in cur and len(cur) < 12:
                    self.expense_amount_field.text = '0.' if not cur else cur + '.'
            elif cur in ('0', '0.00'):
                self.expense_amount_field.text = d
            elif len(cur) < 12:
                self.expense_amount_field.text = cur + d
            self.expense_amount_field.text_color = (0.1, 0.12, 0.16, 1)

        def _bkspc(*_):
            if getattr(self, 'expense_desc_field', None) and self.expense_desc_field.focus:
                self.expense_desc_field.focus = False
                Window.release_all_keyboards()
            cur = self.expense_amount_field.text
            if self._exp_reset_mode and cur == '0.00':
                return
            self._exp_reset_mode = False
            new_val = cur[:-1] if cur else ''
            if not new_val:
                self.expense_amount_field.text = '0.00'
                self.expense_amount_field.text_color = (0.55, 0.58, 0.64, 1)
                self._exp_reset_mode = True
            else:
                self.expense_amount_field.text = new_val
                self.expense_amount_field.text_color = (0.1, 0.12, 0.16, 1)

        grid = MDGridLayout(cols=3, spacing=dp(7), size_hint_y=1)
        for key in ('7', '8', '9', '4', '5', '6', '1', '2', '3', '.', '0', 'DEL'):
            if key == 'DEL':
                del_card = MDCard(md_bg_color=(1, 0.93, 0.93, 1), line_color=(0.94, 0.78, 0.78, 1), line_width=1, radius=[12], elevation=0, ripple_behavior=True, on_release=_bkspc)
                d_fl = MDFloatLayout()
                d_fl.add_widget(MDIcon(icon='backspace-outline', theme_text_color='Custom', text_color=(0.82, 0.14, 0.14, 1), font_size='22sp', size_hint=(None, None), size=(dp(24), dp(24)), halign='center', valign='middle', pos_hint={'center_x': 0.5, 'center_y': 0.5}))
                del_card.add_widget(d_fl)
                grid.add_widget(del_card)
            else:
                key_card = MDCard(md_bg_color=(0.96, 0.97, 0.99, 1), line_color=(0.88, 0.90, 0.94, 1), line_width=1, radius=[12], elevation=0, ripple_behavior=True, on_release=lambda x, k=key: _digit(k))
                key_card.add_widget(MDLabel(text=key, halign='center', valign='middle', font_size='21sp', bold=True, theme_text_color='Custom', text_color=(0.12, 0.14, 0.18, 1)))
                grid.add_widget(key_card)
        content.add_widget(grid)

        if not is_edit:
            content.add_widget(
                self._ui_card_btn(
                    "VOIR L'HISTORIQUE",
                    (0.09, 0.44, 0.84, 1),
                    text_color=(1, 1, 1, 1),
                    icon='history',
                    height=42,
                    radius=12,
                    size_hint_x=1,
                    font_size='13.5sp',
                    elevation=2,
                    on_release=lambda x: [
                        Window.release_all_keyboards(),
                        self.expense_dialog.dismiss(),
                        self.open_expense_history_dialog(),
                    ],
                )
            )

        def _on_save_tap(*args):
            if hasattr(self, 'expense_desc_field'):
                self.expense_desc_field.focus = False
            Window.release_all_keyboards()
            self.submit_expense(None)

        self.btn_submit_exp = self._ui_card_btn(
            'MODIFIER' if is_edit else 'ENREGISTRER',
            (0.09, 0.44, 0.84, 1) if is_edit else (0.0, 0.62, 0.25, 1),
            icon='check-circle-outline',
            size_hint_x=0.64,
            height=48,
            font_size='14sp',
            elevation=1,
            on_release=_on_save_tap,
        )

        btns = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint=(1, None), height=dp(48))
        btns.add_widget(
            self._ui_card_btn(
                'ANNULER',
                (0.92, 0.93, 0.95, 1),
                text_color=(0.35, 0.35, 0.4, 1),
                size_hint_x=0.38,
                height=48,
                font_size='13sp',
                on_release=lambda x: [Window.release_all_keyboards(), self.expense_dialog.dismiss()],
            )
        )
        btns.add_widget(self.btn_submit_exp)
        content.add_widget(btns)

        self.expense_dialog = MDDialog(
            title='',
            type='custom',
            content_cls=content,
            size_hint=(0.94, None),
            radius=[20, 20, 20, 20],
            buttons=[],
        )
        self._fit_dialog(self.expense_dialog, top_pad=14, side_pad=14, bottom_pad=12, spacer_top=0)
        self.expense_dialog.open()

    def submit_expense(self, instance):
        now = time.time()
        if now - getattr(self, '_last_exp_click_time', 0) < 1.2:
            return
        self._last_exp_click_time = now

        amt_dec = FinancialEngine.to_decimal(self.expense_amount_field.text.strip())
        if amt_dec <= 0 or amt_dec >= MAX_AMOUNT_LIMIT:
            self.notify('Montant invalide ou hors limites.', 'error')
            return
        cat = str(getattr(self, '_exp_raw_category', '') or '').strip() or 'Autre'
        desc = self.expense_desc_field.get_value().strip() or '-'
        is_edit = bool(getattr(self, 'editing_expense_id', None))

        if is_edit:
            payload = {'id': self.editing_expense_id, 'amount': float(FinancialEngine.quantize_money(amt_dec)), 'category': cat, 'description': desc}
            url = f'{self.api_base}/api/update_expense'
        else:
            payload = {
                'amount': float(FinancialEngine.quantize_money(amt_dec)),
                'category': cat,
                'description': desc,
                'user_name': self.current_user_name,
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            }
            url = f'{self.api_base}/api/add_expense'

        if not self.is_server_reachable:
            if is_edit:
                self.notify('Modification impossible hors ligne.', 'error')
            else:
                self.save_expense_offline(payload)
                if getattr(self, 'expense_dialog', None):
                    self.expense_dialog.dismiss()
            return

        self.btn_submit_exp.disabled = True
        self.notify('Envoi en cours...', 'info')

        def _on_ok(req, res):
            self.btn_submit_exp.disabled = False
            if isinstance(res, dict) and res.get('status') == 'success':
                self.notify('Opération réussie ✅', 'success')
                self.fetch_dashboard_stats()
                self.fetch_admin_stats()
                if getattr(self, 'expense_dialog', None):
                    self.expense_dialog.dismiss()
                if is_edit:
                    self.open_expense_history_dialog()
            else:
                msg = ServerProtocol.translate_server_error_fr(res.get('message', '') if isinstance(res, dict) else '')
                self.show_server_error_dialog('Refus du serveur', msg)

        def _on_fail(req, err):
            self.btn_submit_exp.disabled = False
            is_biz, msg = ApiClient.extract_error_message(req, err)
            if is_biz:
                self.show_server_error_dialog('Refus du serveur', msg)
            elif is_edit:
                self.notify('Modification impossible hors ligne.', 'error')
            else:
                self.save_expense_offline(payload)
                if getattr(self, 'expense_dialog', None):
                    self.expense_dialog.dismiss()

        UrlRequest(url, req_body=json.dumps(payload), method='POST', on_success=_on_ok, on_failure=_on_fail, on_error=_on_fail, timeout=8)

    def save_expense_offline(self, payload: dict):
        payload['is_expense'] = True
        key_name = f'{int(time.time())}_{random.randint(1000, 9999)}_EXP'
        self.offline_store.put(key_name, order_data=payload, synced=False, sync_timestamp=0)
        self.notify('Hors ligne : dépense sauvegardée localement.', 'warning')
        self._reset_notification_state(0)

    def open_expense_history_dialog(self, instance=None):
        from kivy.graphics import Color, RoundedRectangle
        from kivy.uix.recycleboxlayout import RecycleBoxLayout

        if getattr(self, 'expense_dialog', None):
            self.expense_dialog.dismiss()
        if getattr(self, 'history_exp_dialog', None):
            try:
                self.history_exp_dialog.dismiss()
            except Exception:
                pass
        today_str = datetime.now().strftime('%Y-%m-%d')
        self.expense_start_date = today_str
        self.expense_end_date = today_str
        self.current_exp_category = FAM_ALL
        self._exp_raw_cache = None
        self.exp_list_source = []
        self.exp_page_offset = 0
        self.is_loading_more_exp = False
        self._exp_seq = getattr(self, '_exp_seq', 0) + 1

        class _ExpenseRecycleItem(RecycleDataViewBehavior, MDCard):
            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                self.orientation = 'horizontal'
                self.size_hint_y = None
                self.height = dp(96)
                self.padding = [dp(10), dp(10)]
                self.spacing = dp(10)
                self.radius = [12]
                self.elevation = 0
                self.md_bg_color = (1, 1, 1, 1)
                self.line_color = (0.89, 0.91, 0.94, 1)
                self.line_width = 1
                self.raw_data = None
                self.is_info = False

                self.icon_badge = MDFloatLayout(
                    size_hint=(None, None),
                    size=(dp(40), dp(40)),
                    pos_hint={'center_y': 0.5},
                )
                with self.icon_badge.canvas.before:
                    self._badge_bg_color = Color(0.94, 0.95, 0.97, 1)
                    self._badge_rect = RoundedRectangle(pos=self.icon_badge.pos, size=self.icon_badge.size, radius=[dp(20)])

                def _sync_badge(inst, val):
                    self._badge_rect.pos = inst.pos
                    self._badge_rect.size = inst.size

                self.icon_badge.bind(pos=_sync_badge, size=_sync_badge)

                self.ico_cat = MDIcon(
                    icon='cash-minus',
                    theme_text_color='Custom',
                    text_color=(0.80, 0.14, 0.14, 1),
                    font_size='22sp',
                    size_hint=(None, None),
                    size=(dp(24), dp(24)),
                    halign='center',
                    valign='middle',
                    pos_hint={'center_x': 0.5, 'center_y': 0.5},
                )
                self.icon_badge.add_widget(self.ico_cat)
                self.add_widget(self.icon_badge)

                info_box = MDBoxLayout(
                    orientation='vertical',
                    size_hint_x=1,
                    size_hint_y=1,
                    spacing=dp(2),
                )
                top_row = MDBoxLayout(
                    orientation='horizontal',
                    size_hint_y=None,
                    height=dp(22),
                    spacing=dp(6),
                )
                self.lbl_cat = MDLabel(
                    text='',
                    font_name='ArabicFont',
                    font_style='Subtitle2',
                    bold=True,
                    theme_text_color='Primary',
                    halign='left',
                    valign='middle',
                    max_lines=1,
                    shorten=True,
                    shorten_from='right',
                    size_hint_x=0.56,
                )
                self.lbl_cat.bind(size=lambda inst, val: setattr(inst, 'text_size', val))

                self.lbl_amt = MDLabel(
                    text='',
                    font_name='ArabicFont',
                    font_style='Subtitle2',
                    bold=True,
                    theme_text_color='Custom',
                    text_color=(0.82, 0.12, 0.12, 1),
                    halign='right',
                    valign='middle',
                    max_lines=1,
                    size_hint_x=0.44,
                )
                self.lbl_amt.bind(size=lambda inst, val: setattr(inst, 'text_size', val))
                top_row.add_widget(self.lbl_cat)
                top_row.add_widget(self.lbl_amt)
                info_box.add_widget(top_row)

                self.lbl_desc = MDLabel(
                    text='',
                    font_name='ArabicFont',
                    font_style='Caption',
                    theme_text_color='Secondary',
                    halign='left',
                    valign='center',
                    max_lines=2,
                    shorten=True,
                    shorten_from='right',
                    size_hint_y=1,
                )
                self.lbl_desc.bind(size=lambda inst, val: setattr(inst, 'text_size', val))
                info_box.add_widget(self.lbl_desc)

                self.lbl_meta = MDLabel(
                    text='',
                    font_name='ArabicFont',
                    font_style='Caption',
                    theme_text_color='Hint',
                    halign='left',
                    valign='middle',
                    max_lines=1,
                    shorten=True,
                    shorten_from='right',
                    size_hint_y=None,
                    height=dp(16),
                )
                self.lbl_meta.bind(size=lambda inst, val: setattr(inst, 'text_size', val))
                info_box.add_widget(self.lbl_meta)
                self.add_widget(info_box)

                self.acts_box = MDBoxLayout(
                    orientation='horizontal',
                    size_hint=(None, None),
                    size=(dp(74), dp(34)),
                    spacing=dp(6),
                    pos_hint={'center_y': 0.5},
                )
                self.btn_edit = MDCard(
                    size_hint=(None, None),
                    size=(dp(34), dp(34)),
                    radius=[10],
                    elevation=0,
                    md_bg_color=(0.91, 0.95, 1, 1),
                    ripple_behavior=True,
                    on_release=self._on_edit,
                )
                e_fl = MDFloatLayout()
                e_fl.add_widget(
                    MDIcon(
                        icon='pencil-outline',
                        theme_text_color='Custom',
                        text_color=(0.08, 0.45, 0.82, 1),
                        font_size='18sp',
                        size_hint=(None, None),
                        size=(dp(20), dp(20)),
                        halign='center',
                        valign='middle',
                        pos_hint={'center_x': 0.5, 'center_y': 0.5},
                    )
                )
                self.btn_edit.add_widget(e_fl)

                self.btn_del = MDCard(
                    size_hint=(None, None),
                    size=(dp(34), dp(34)),
                    radius=[10],
                    elevation=0,
                    md_bg_color=(1, 0.93, 0.93, 1),
                    ripple_behavior=True,
                    on_release=self._on_delete,
                )
                d_fl = MDFloatLayout()
                d_fl.add_widget(
                    MDIcon(
                        icon='trash-can-outline',
                        theme_text_color='Custom',
                        text_color=(0.82, 0.12, 0.12, 1),
                        font_size='18sp',
                        size_hint=(None, None),
                        size=(dp(20), dp(20)),
                        halign='center',
                        valign='middle',
                        pos_hint={'center_x': 0.5, 'center_y': 0.5},
                    )
                )
                self.btn_del.add_widget(d_fl)

                self.acts_box.add_widget(self.btn_edit)
                self.acts_box.add_widget(self.btn_del)
                self.add_widget(self.acts_box)

            def _on_edit(self, *args):
                if self.is_info or not self.raw_data:
                    return
                app = MDApp.get_running_app()
                if app:
                    if getattr(app, 'history_exp_dialog', None):
                        app.history_exp_dialog.dismiss()
                    app.open_add_expense_dialog(edit_data=self.raw_data)

            def _on_delete(self, *args):
                if self.is_info or not self.raw_data:
                    return
                app = MDApp.get_running_app()
                if app and self.raw_data.get('id') is not None:
                    app.confirm_delete_expense(self.raw_data['id'])

            def refresh_view_attrs(self, rv, index, data):
                self.index = index
                self.raw_data = data.get('raw_data')
                self.is_info = bool(data.get('is_info', False))

                self._badge_bg_color.rgba = data.get('icon_bg', [0.94, 0.95, 0.97, 1])
                self.ico_cat.icon = data.get('icon_name', 'cash-minus')
                self.ico_cat.text_color = data.get('icon_color', [0.80, 0.14, 0.14, 1])

                self.lbl_cat.text = data.get('cat_text', '')
                self.lbl_amt.text = data.get('amt_text', '')
                self.lbl_desc.text = data.get('desc_text', '')
                self.lbl_meta.text = data.get('meta_text', '')

                if self.is_info:
                    self.md_bg_color = data.get('bg_color', [0.98, 0.98, 0.99, 1])
                    self.line_color = (0.90, 0.91, 0.94, 1)
                    self.acts_box.size = (0, 0)
                    self.acts_box.opacity = 0
                    self.acts_box.disabled = True
                    self.btn_edit.disabled = True
                    self.btn_del.disabled = True
                    self.lbl_cat.size_hint_x = 1.0
                    self.lbl_amt.size_hint_x = 0.0
                    self.lbl_meta.height = 0
                    self.lbl_meta.opacity = 0
                else:
                    self.md_bg_color = data.get('bg_color', [1, 1, 1, 1])
                    self.line_color = (0.89, 0.91, 0.94, 1)
                    self.acts_box.size = (dp(74), dp(34))
                    self.acts_box.opacity = 1
                    self.acts_box.disabled = False
                    self.btn_edit.disabled = False
                    self.btn_del.disabled = False
                    self.lbl_cat.size_hint_x = 0.56
                    self.lbl_amt.size_hint_x = 0.44
                    self.lbl_meta.height = dp(16)
                    self.lbl_meta.opacity = 1

                return super().refresh_view_attrs(rv, index, {})

        class _ExpenseRecycleView(_SmoothRecycleView):
            def __init__(self, app_ref, **kwargs):
                super().__init__(**kwargs)
                self.app_ref = app_ref

            def on_scroll_y(self, instance, value):
                if getattr(self, '_restoring_scroll', False):
                    return
                if value <= 0.15 and not self.loading_lock and len(self.data) >= 15:
                    if (
                        not getattr(self.app_ref, 'is_loading_more_exp', False)
                        and getattr(self.app_ref, 'exp_page_offset', 0) < len(getattr(self.app_ref, 'exp_list_source', []))
                    ):
                        self.loading_lock = True
                        self.app_ref.load_more_expenses()

        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, height=min(dp(595), Window.height * 0.82), padding=[0, dp(2), 0, 0])
        filter_card = MDCard(orientation='vertical', size_hint=(1, None), adaptive_height=True, radius=[12], elevation=0, md_bg_color=(0.96, 0.97, 0.99, 1), line_color=(0.88, 0.9, 0.94, 1), line_width=1, padding=dp(8), spacing=dp(8))

        tabs_container, self.exp_period_btns = self._ui_period_tabs(self.filter_expenses_list, self.open_expense_date_picker, include_all_time=True)
        filter_card.add_widget(tabs_container)

        self.btn_exp_filter = MDCard(orientation='horizontal', size_hint=(1, None), height=dp(38), radius=[10], elevation=0, md_bg_color=(0.22, 0.24, 0.28, 1), ripple_behavior=True, padding=[dp(12), 0], spacing=dp(8), on_release=self.open_expense_filter_menu)
        self.btn_exp_filter.add_widget(MDIcon(icon='filter-variant', theme_text_color='Custom', text_color=(1, 1, 1, 1), font_size='18sp', size_hint_x=None, width=dp(20), pos_hint={'center_y': 0.5}))
        self.lbl_exp_filter = MDLabel(text='FILTRER PAR CATÉGORIE', halign='center', valign='middle', bold=True, font_size='13sp', theme_text_color='Custom', text_color=(1, 1, 1, 1))
        self.btn_exp_filter.add_widget(self.lbl_exp_filter)
        self.btn_exp_filter.add_widget(MDIcon(icon='chevron-down', theme_text_color='Custom', text_color=(1, 1, 1, 1), font_size='20sp', size_hint_x=None, width=dp(20), pos_hint={'center_y': 0.5}))
        filter_card.add_widget(self.btn_exp_filter)

        self.lbl_exp_period = MDLabel(text='', halign='center', font_style='Caption', bold=True, theme_text_color='Secondary', size_hint_y=None, height=dp(18))
        filter_card.add_widget(self.lbl_exp_period)
        content.add_widget(filter_card)

        self.rv_expenses = _ExpenseRecycleView(self, size_hint=(1, 1))
        lm_exp = RecycleBoxLayout(
            default_size=(None, dp(96)),
            default_size_hint=(1, None),
            size_hint_y=None,
            orientation='vertical',
            spacing=dp(8),
            padding=[dp(2), dp(4)],
        )
        lm_exp.bind(minimum_height=lm_exp.setter('height'))
        lm_exp.viewclass = _ExpenseRecycleItem
        self.rv_expenses.add_widget(lm_exp)
        self.rv_expenses.viewclass = _ExpenseRecycleItem
        content.add_widget(self.rv_expenses)

        total_card = MDCard(orientation='horizontal', size_hint=(1, None), height=dp(46), radius=[12], elevation=0, md_bg_color=(1, 0.95, 0.95, 1), line_color=(0.92, 0.72, 0.72, 1), line_width=1, padding=[dp(14), 0])
        total_card.add_widget(MDLabel(text='TOTAL DÉPENSES', font_style='Caption', bold=True, theme_text_color='Custom', text_color=(0.75, 0.15, 0.15, 1), valign='middle', size_hint_x=0.45))
        self.lbl_exp_total = MDLabel(text='0,00 DA', bold=True, font_style='H6', theme_text_color='Custom', text_color=(0.82, 0.1, 0.1, 1), halign='right', valign='middle', size_hint_x=0.55)
        total_card.add_widget(self.lbl_exp_total)
        content.add_widget(total_card)

        btns = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint=(1, None), height=dp(48))
        btns.add_widget(self._ui_card_btn('FERMER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), size_hint_x=0.38, on_release=lambda x: self.history_exp_dialog.dismiss()))
        btns.add_widget(self._ui_card_btn('NOUVELLE', self.theme_cls.primary_color, icon='plus-circle-outline', size_hint_x=0.62, font_size='14sp', elevation=1, on_release=lambda x: [self.history_exp_dialog.dismiss(), self.open_add_expense_dialog()]))
        content.add_widget(btns)

        self.history_exp_dialog = MDDialog(
            title='Historique des dépenses',
            type='custom',
            content_cls=content,
            size_hint=(0.96, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.history_exp_dialog)
        self.history_exp_dialog.open()
        self.filter_expenses_list('auj')

    def open_expense_date_picker(self, instance):
        dp_dlg = MDDatePicker(mode='range')
        dp_dlg.bind(on_save=lambda inst, val, dr: self.filter_expenses_list('custom', dr[0], dr[-1]) if dr else self.filter_expenses_list('custom', val, val))
        dp_dlg.open()

    def filter_expenses_list(self, ftype: str = 'auj', start_d=None, end_d=None):
        today = datetime.now().date()
        cal_lbl = 'CAL'
        active_k = ftype
        if ftype == 'custom' and start_d:
            s_d, e_d = start_d, (end_d or start_d)
            cal_lbl = s_d.strftime('%d/%m') if s_d == e_d else 'CAL'
        elif ftype == 'hier':
            s_d = e_d = today - timedelta(days=1)
        elif ftype == 'semaine':
            s_d = today - timedelta(days=(today.weekday() + 2) % 7)
            e_d = today
        elif ftype == 'mois':
            s_d = today.replace(day=1)
            e_d = today
        elif ftype == 'tout':
            s_d = datetime.strptime('2000-01-01', '%Y-%m-%d').date()
            e_d = today
        else:
            active_k = 'auj'
            s_d = e_d = today

        if getattr(self, 'exp_period_btns', None):
            self._activate_period_tab(self.exp_period_btns, active_k, cal_lbl)

        self.expense_start_date = str(s_d)
        self.expense_end_date = str(e_d)
        if getattr(self, 'lbl_exp_period', None):
            if active_k == 'tout':
                self.lbl_exp_period.text = 'Période : Tout le temps'
            else:
                self.lbl_exp_period.text = f"Date : {s_d.strftime('%d/%m/%Y')}" if s_d == e_d else f"Du {s_d.strftime('%d/%m/%Y')} au {e_d.strftime('%d/%m/%Y')}"
        self.fetch_expenses_list()

    def open_expense_filter_menu(self, instance):
        cur_cat = getattr(self, 'current_exp_category', FAM_ALL)
        options = [{'label': 'Tout', 'code': FAM_ALL, 'icon': 'filter-check', 'color': (0.1, 0.45, 0.85, 1)}]
        for c in EXPENSE_CATEGORIES:
            st = get_expense_style(c)
            options.append({'label': c, 'code': c, 'icon': st['icon'], 'color': st['color']})
        self.hist_filter_dialog = self._ui_filter_menu('Filtrer par catégorie', options, cur_cat, self._apply_expense_filter)

    def _apply_expense_filter(self, code: str):
        self.current_exp_category = code
        if getattr(self, 'btn_exp_filter', None) and getattr(self, 'lbl_exp_filter', None):
            if code == FAM_ALL:
                self.btn_exp_filter.md_bg_color = (0.22, 0.24, 0.28, 1)
                self.lbl_exp_filter.text = 'FILTRER PAR CATÉGORIE'
            else:
                self.btn_exp_filter.md_bg_color = (0, 0.55, 0.8, 1)
                self.lbl_exp_filter.text = f'FILTRE : {code}'

        cache = getattr(self, '_exp_raw_cache', None)
        if cache and cache.get('start') == self.expense_start_date and cache.get('end') == self.expense_end_date:
            self._exp_seq = getattr(self, '_exp_seq', 0) + 1
            seq = self._exp_seq
            self.exp_list_source = []
            self.exp_page_offset = 0
            self.is_loading_more_exp = False
            if getattr(self, 'rv_expenses', None):
                self.rv_expenses.loading_lock = False
            threading.Thread(
                target=self._prepare_expenses_worker,
                args=(cache.get('data', []), code, seq),
                daemon=True,
            ).start()
        else:
            self.fetch_expenses_list()

    def fetch_expenses_list(self):
        self._exp_seq = getattr(self, '_exp_seq', 0) + 1
        seq = self._exp_seq
        self._exp_raw_cache = None
        self.exp_list_source = []
        self.exp_page_offset = 0
        self.is_loading_more_exp = False
        if getattr(self, 'rv_expenses', None):
            self.rv_expenses.loading_lock = False
        if getattr(self, 'lbl_exp_total', None):
            self.lbl_exp_total.text = '0,00 DA'

        if not self.is_server_reachable:
            if getattr(self, 'rv_expenses', None):
                self._preserve_rv_scroll_on_append(
                    self.rv_expenses,
                    [{
                        'cat_text': 'Hors Ligne',
                        'amt_text': '',
                        'desc_text': 'Historique indisponible hors ligne.',
                        'meta_text': '',
                        'icon_name': 'wifi-off',
                        'icon_color': [0.5, 0.5, 0.5, 1],
                        'icon_bg': [0.93, 0.94, 0.96, 1],
                        'bg_color': [1, 1, 1, 1],
                        'is_info': True,
                        'raw_data': None,
                    }],
                    reset=True,
                )
            return

        if getattr(self, 'rv_expenses', None):
            self._preserve_rv_scroll_on_append(
                self.rv_expenses,
                [{
                    'cat_text': 'Chargement...',
                    'amt_text': '',
                    'desc_text': 'Veuillez patienter',
                    'meta_text': '',
                    'icon_name': 'timer-sand',
                    'icon_color': [0.5, 0.5, 0.5, 1],
                    'icon_bg': [0.94, 0.95, 0.97, 1],
                    'bg_color': [1, 1, 1, 1],
                    'is_info': True,
                    'raw_data': None,
                }],
                reset=True,
            )

        req_start = self.expense_start_date
        req_end = self.expense_end_date
        url = f'{self.api_base}/api/get_expenses?start_date={req_start}&end_date={req_end}'

        def _on_ok(req, res):
            if seq != getattr(self, '_exp_seq', 0):
                return
            if not isinstance(res, dict) or res.get('status') != 'success':
                self.notify('Erreur de chargement des dépenses.', 'error')
                if getattr(self, 'rv_expenses', None):
                    self._preserve_rv_scroll_on_append(
                        self.rv_expenses,
                        [{
                            'cat_text': 'Erreur',
                            'amt_text': '',
                            'desc_text': 'Erreur de chargement des dépenses.',
                            'meta_text': '',
                            'icon_name': 'alert-circle-outline',
                            'icon_color': [0.82, 0.12, 0.12, 1],
                            'icon_bg': [1, 0.93, 0.93, 1],
                            'bg_color': [1, 1, 1, 1],
                            'is_info': True,
                            'raw_data': None,
                        }],
                        reset=True,
                    )
                return

            raw_list = res.get('data', [])
            self._exp_raw_cache = {'start': req_start, 'end': req_end, 'data': raw_list}
            cat_filter = getattr(self, 'current_exp_category', FAM_ALL)
            threading.Thread(
                target=self._prepare_expenses_worker,
                args=(raw_list, cat_filter, seq),
                daemon=True,
            ).start()

        def _on_fail(req, err):
            if seq != getattr(self, '_exp_seq', 0):
                return
            self.notify('Erreur réseau', 'error')
            if getattr(self, 'rv_expenses', None):
                self._preserve_rv_scroll_on_append(
                    self.rv_expenses,
                    [{
                        'cat_text': 'Erreur',
                        'amt_text': '',
                        'desc_text': 'Erreur de connexion serveur.',
                        'meta_text': '',
                        'icon_name': 'wifi-off',
                        'icon_color': [0.82, 0.12, 0.12, 1],
                        'icon_bg': [1, 0.93, 0.93, 1],
                        'bg_color': [1, 1, 1, 1],
                        'is_info': True,
                        'raw_data': None,
                    }],
                    reset=True,
                )

        UrlRequest(url, on_success=_on_ok, on_failure=_on_fail, on_error=_on_fail, timeout=6)

    def _prepare_expenses_worker(self, raw_data: list, cat_filter: str, seq: int):
        total = Decimal('0.00')
        entries = []
        for item in raw_data or []:
            if seq != getattr(self, '_exp_seq', 0):
                return
            cat_raw = str(item.get('category', 'Autre') or 'Autre')
            if cat_filter != FAM_ALL and cat_raw.strip() != cat_filter:
                continue
            amt = FinancialEngine.to_decimal(item.get('amount', 0))
            total += amt
            entries.append({'_server_raw': item, '_amt': amt, '_cat_raw': cat_raw})

        if not entries:
            entries.append({
                '_preformatted': {
                    'cat_text': 'Information',
                    'amt_text': '',
                    'desc_text': 'Aucune dépense sur cette période.',
                    'meta_text': '',
                    'icon_name': 'receipt-text-outline',
                    'icon_color': [0.5, 0.5, 0.5, 1],
                    'icon_bg': [0.93, 0.94, 0.96, 1],
                    'bg_color': [0.98, 0.98, 0.99, 1],
                    'is_info': True,
                    'raw_data': None,
                }
            })

        self._apply_expenses_source(entries, total, seq)

    def confirm_delete_expense(self, exp_id: int):
        def _do_delete():
            def _on_ok(req, res):
                if isinstance(res, dict) and res.get('status') == 'success':
                    self.notify('Dépense supprimée', 'success')
                    self.fetch_expenses_list()
                    self.fetch_dashboard_stats()
                    self.fetch_admin_stats()
                else:
                    self.notify('Erreur lors de la suppression.', 'error')

            UrlRequest(f'{self.api_base}/api/delete_expense', req_body=json.dumps({'id': exp_id}), method='POST', on_success=_on_ok, timeout=6)

        self.del_exp_dialog = self._ui_confirm_dialog(
            title='Confirmer la suppression',
            message='Voulez-vous vraiment supprimer cette dépense ?\nCette action est irréversible.',
            confirm_text='SUPPRIMER',
            icon='trash-can-outline',
            confirm_icon='trash-can-outline',
            on_confirm=_do_delete,
        )

    def fetch_entities(self, entity_type: str):
        encoded_user = urllib.parse.quote(self.current_user_name)
        UrlRequest(
            f'{self.api_base}/api/entities?type={entity_type}&username={encoded_user}',
            on_success=lambda r, x: self._on_entities_loaded(entity_type, x),
        )

    def update_local_entity_balance(self, entity_id, change_amount: float):
        if not entity_id:
            return
        for is_client, data_list in ((True, self.all_clients), (False, self.all_suppliers)):
            target = next((e for e in data_list if e.get('id') == entity_id), None)
            if target:
                new_bal = FinancialEngine.quantize_money(FinancialEngine.to_decimal(target.get('balance', 0)) + FinancialEngine.to_decimal(change_amount))
                target['balance'] = float(new_bal)
                self.cache_store.put('clients' if is_client else 'suppliers', data=data_list)
                break

    def show_entity_selection_dialog(self, x, next_action=None):
        self.pending_entity_next_action = next_action
        is_client_mode = self.current_mode in ('sale', 'return_sale', 'client_payment', 'invoice_sale', 'proforma', 'stock_out')
        title = 'Choisir un Client' if is_client_mode else 'Choisir un Fournisseur'

        content = MDBoxLayout(
            orientation='vertical',
            spacing=dp(10),
            size_hint_y=None,
            height=min(dp(580), Window.height * 0.80),
            padding=[0, dp(2), 0, 0],
        )
        search_card = MDCard(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(50),
            radius=[12],
            elevation=0,
            md_bg_color=(0.95, 0.96, 0.98, 1),
            line_color=(0.86, 0.88, 0.93, 1),
            line_width=1,
            padding=[dp(12), 0, dp(8), 0],
            spacing=dp(8),
        )
        self.entity_search = SmartTextField(
            hint_text='Rechercher par nom ou tél...',
            mode='line',
            line_color_normal=(0, 0, 0, 0),
            line_color_focus=(0, 0, 0, 0),
            icon_right='magnify',
            pos_hint={'center_y': 0.5},
        )
        self.entity_search.bind(text=self.filter_entities)
        search_card.add_widget(self.entity_search)
        content.add_widget(search_card)

        self.rv_entity = EntityRecycleView()
        self.rv_entity.size_hint_y = 1
        content.add_widget(self.rv_entity)
        content.add_widget(
            self._ui_card_btn(
                'ANNULER',
                (0.92, 0.93, 0.95, 1),
                text_color=(0.35, 0.35, 0.4, 1),
                height=46,
                on_release=lambda *a: self.entity_dialog.dismiss() if getattr(self, 'entity_dialog', None) else None,
            )
        )

        self.entities_source = self.all_clients if is_client_mode else self.all_suppliers
        self.entity_dialog = MDDialog(
            title=title,
            type='custom',
            content_cls=content,
            size_hint=(0.96, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.entity_dialog)
        self.entity_dialog.open()
        self.populate_entity_list(self.entities_source)

    def _on_entities_loaded(self, entity_type: str, data):
        entities = data if isinstance(data, list) else []
        key = 'clients' if entity_type == 'account' else 'suppliers'
        if entity_type == 'account':
            self.all_clients = entities
        else:
            self.all_suppliers = entities
        Clock.schedule_once(lambda dt: self.cache_store.put(key, data=entities), 0.1)
        if getattr(self, 'mgmt_dialog', None) and self.mgmt_dialog.parent and self.current_entity_type_mgmt == entity_type:
            self.filter_entities_for_manager(self.entity_search.get_value() if hasattr(self, 'entity_search') else '')
        if getattr(self, 'entity_dialog', None) and self.entity_dialog.parent:
            is_client_mode = self.current_mode in ('sale', 'return_sale', 'client_payment', 'invoice_sale', 'proforma', 'stock_out')
            expected_type = 'account' if is_client_mode else 'supplier'
            if expected_type == entity_type:
                self.entities_source = entities
                q = self.entity_search.get_value() if hasattr(self, 'entity_search') else ''
                self.filter_entities(self.entity_search if hasattr(self, 'entity_search') else None, q)

    def filter_entities(self, instance, text=None):
        query = instance.get_value() if hasattr(instance, 'get_value') else (text or '')
        if self._entity_search_event:
            self._entity_search_event.cancel()
        self._entity_search_event = Clock.schedule_once(lambda dt: self._start_entity_bg_search(query), 0.25)

    def _start_entity_bg_search(self, query: str):
        self._entity_search_seq = getattr(self, '_entity_search_seq', 0) + 1
        seq = self._entity_search_seq
        source_copy = list(getattr(self, 'entities_source', []))
        threading.Thread(target=self._entity_search_worker, args=(query, source_copy, seq), daemon=True).start()

    def _entity_search_worker(self, query: str, source_list=None, search_seq: int = 0):
        if search_seq and search_seq != getattr(self, '_entity_search_seq', 0):
            return
        src = source_list if source_list is not None else list(getattr(self, 'entities_source', []))
        if not query or not str(query).strip():
            self.populate_entity_list(src, search_seq=search_seq)
            return
        txt = str(query).lower().strip()
        filtered = [e for e in src if txt in str(e.get('name', '')).lower() or txt in str(e.get('phone', '')).lower()]
        if search_seq and search_seq != getattr(self, '_entity_search_seq', 0):
            return
        self.populate_entity_list(filtered, search_seq=search_seq)

    def load_more_expenses(self, reset: bool = False):
        if getattr(self, 'is_loading_more_exp', False) and not reset:
            return
        if reset:
            self.exp_page_offset = 0
            self.is_loading_more_exp = False
            if getattr(self, 'rv_expenses', None):
                self.rv_expenses.loading_lock = False
                self.rv_expenses.scroll_y = 1.0
                self.rv_expenses.data = []

        src = getattr(self, 'exp_list_source', [])
        total_items = len(src)
        if self.exp_page_offset >= total_items:
            self.is_loading_more_exp = False
            if getattr(self, 'rv_expenses', None):
                self.rv_expenses.loading_lock = False
            return

        self.is_loading_more_exp = True
        start = self.exp_page_offset
        batch_size = getattr(self, 'batch_size', 50)
        end = min(start + batch_size, total_items)
        batch = src[start:end]
        seq = getattr(self, '_exp_seq', 0)
        threading.Thread(
            target=self._process_expenses_batch,
            args=(batch, reset, len(batch), seq),
            daemon=True,
        ).start()

    def _process_expenses_batch(self, batch: list, reset: bool, batch_len: int, seq: int):
        rv_data = []
        for entry in batch:
            try:
                if seq != getattr(self, '_exp_seq', 0):
                    return
                if '_preformatted' in entry:
                    rv_data.append(entry['_preformatted'])
                    continue
                item = entry['_server_raw']
                amt = entry['_amt']
                cat_raw = entry['_cat_raw']
                desc_raw = str(item.get('description', '-') or '-')
                user_raw = str(item.get('user', '') or '')
                st = get_expense_style(cat_raw)
                rv_data.append({
                    'cat_text': self.fix_text(cat_raw),
                    'amt_text': FinancialEngine.format_money(amt),
                    'desc_text': self.fix_text(desc_raw),
                    'meta_text': f"{item.get('date', '')} | {self.fix_text(user_raw)}",
                    'icon_name': st['icon'],
                    'icon_color': list(st['color']),
                    'icon_bg': list(st['bg']),
                    'bg_color': [1, 1, 1, 1],
                    'is_info': False,
                    'raw_data': item,
                })
            except Exception:
                continue
        self._append_expenses_to_rv(rv_data, reset, batch_len, seq)

    @mainthread
    def _append_expenses_to_rv(self, new_data: list, reset: bool, consumed_len: int, seq: int):
        if seq != getattr(self, '_exp_seq', 0):
            return
        if not getattr(self, 'rv_expenses', None) or not getattr(self, 'history_exp_dialog', None) or not self.history_exp_dialog.parent:
            self.is_loading_more_exp = False
            return
        if reset:
            self.exp_page_offset = consumed_len
        else:
            self.exp_page_offset += consumed_len
        self._preserve_rv_scroll_on_append(self.rv_expenses, new_data, reset)
        self.is_loading_more_exp = False

    @mainthread
    def _apply_expenses_source(self, source_entries: list, total: Decimal, seq: int):
        if seq != getattr(self, '_exp_seq', 0):
            return
        if not getattr(self, 'history_exp_dialog', None) or not self.history_exp_dialog.parent:
            return
        if getattr(self, 'lbl_exp_total', None):
            self.lbl_exp_total.text = FinancialEngine.format_money(total)
        self.exp_list_source = source_entries
        self.exp_page_offset = 0
        self.is_loading_more_exp = False
        if getattr(self, 'rv_expenses', None):
            self.rv_expenses.loading_lock = False
            self.rv_expenses.refresh_from_data()
        self.load_more_expenses(reset=True)

    @mainthread
    def populate_entity_list(self, entities: list, search_seq: int = 0):
        if search_seq and search_seq != getattr(self, '_entity_search_seq', 0):
            return
        if not getattr(self, 'entity_dialog', None) or not self.entity_dialog.parent:
            return
        defaults = [e for e in entities if ServerProtocol.is_default_entity_name(e.get('name', ''))]
        others = sorted(
            [e for e in entities if not ServerProtocol.is_default_entity_name(e.get('name', ''))],
            key=lambda x: str(x.get('name', '')).lower(),
        )
        final_list = others if self.current_mode in ('client_payment', 'supplier_payment') else defaults + others

        self._entity_seq = getattr(self, '_entity_seq', 0) + 1
        self.entity_list_source = final_list
        self.entity_page_offset = 0
        self.is_loading_more_entity = False
        if getattr(self, 'rv_entity', None):
            self.rv_entity.loading_lock = False
            self.rv_entity.refresh_from_data()
        self.load_more_entities(reset=True)

    def load_more_entities(self, reset: bool = False):
        if getattr(self, 'is_loading_more_entity', False) and not reset:
            return
        if reset:
            self.entity_page_offset = 0
            self.is_loading_more_entity = False
            if getattr(self, 'rv_entity', None):
                self.rv_entity.loading_lock = False
                self.rv_entity.scroll_y = 1.0
                self.rv_entity.data = []

        src = getattr(self, 'entity_list_source', [])
        total_items = len(src)
        if self.entity_page_offset >= total_items:
            self.is_loading_more_entity = False
            if getattr(self, 'rv_entity', None):
                self.rv_entity.loading_lock = False
            return

        self.is_loading_more_entity = True
        start = self.entity_page_offset
        batch_size = getattr(self, 'batch_size', 50)
        end = min(start + batch_size, total_items)
        batch = src[start:end]
        is_client_mode = self.current_mode in ('sale', 'return_sale', 'client_payment', 'invoice_sale', 'proforma', 'stock_out')
        seq = getattr(self, '_entity_seq', 0)
        threading.Thread(
            target=self._process_entity_batch,
            args=(batch, reset, len(batch), is_client_mode, seq),
            daemon=True,
        ).start()

    def _process_entity_batch(self, batch: list, reset: bool, batch_len: int, is_client_mode: bool, seq: int):
        bal_color_hex = '00A844' if is_client_mode else 'D50000'
        rv_data = []
        for e in batch:
            try:
                raw_name = e.get('name', '')
                if ServerProtocol.is_default_entity_name(raw_name):
                    display_name = 'Client' if is_client_mode else 'Fournisseur'
                    balance_markup = '[b][color=1565C0]-- Direct (Comptoir) --[/color][/b]'
                    icon_name, icon_col = 'store', [0.08, 0.42, 0.78, 1]
                    bg_c, icon_bg = [0.95, 0.97, 1, 1], [0.86, 0.92, 1, 1]
                else:
                    display_name = raw_name
                    bal = FinancialEngine.to_decimal(e.get('balance', 0))
                    cat = ServerProtocol.to_ui_price_category(e.get('price_category', ''))
                    cat_suffix = f'  •  [color=555555]{cat}[/color]' if (is_client_mode and cat != 'Détail') else ''
                    balance_markup = f'Solde : [color={bal_color_hex}][b]{FinancialEngine.format_money(bal)}[/b][/color]{cat_suffix}'
                    icon_name = 'account-check' if bal <= 0 else 'account-alert'
                    icon_col = [0, 0.65, 0.25, 1] if bal <= 0 else [0.85, 0.1, 0.1, 1]
                    bg_c = [1, 1, 1, 1]
                    icon_bg = [0.91, 0.98, 0.93, 1] if bal <= 0 else [1, 0.92, 0.92, 1]

                rv_data.append({
                    'raw_name': display_name,
                    'balance_text': balance_markup,
                    'icon': icon_name,
                    'icon_color': icon_col,
                    'bg_color': bg_c,
                    'icon_bg': icon_bg,
                    'raw_data': e,
                })
            except Exception:
                continue
        self._append_entities_to_rv(rv_data, reset, batch_len, seq)

    @mainthread
    def _append_entities_to_rv(self, new_data: list, reset: bool, consumed_len: int, seq: int):
        if seq != getattr(self, '_entity_seq', 0):
            return
        if not getattr(self, 'rv_entity', None) or not getattr(self, 'entity_dialog', None) or not self.entity_dialog.parent:
            self.is_loading_more_entity = False
            return
        if reset:
            self.entity_page_offset = consumed_len
        else:
            self.entity_page_offset += consumed_len
        self._preserve_rv_scroll_on_append(self.rv_entity, new_data, reset)
        self.is_loading_more_entity = False

    def select_entity_from_rv(self, entity_data: dict):
        raw_name = entity_data.get('name', '')
        final_name = 'COMPTOIR' if ServerProtocol.is_default_entity_name(raw_name) else raw_name
        self.selected_entity = {
            'id': entity_data['id'],
            'name': final_name,
            'category': ServerProtocol.to_ui_price_category(entity_data.get('price_category', 'Détail')),
        }
        is_supp = self.current_mode in ('purchase', 'return_purchase', 'invoice_purchase', 'order_purchase', 'stock_in', 'supplier_payment')
        if hasattr(self, 'btn_ent_screen'):
            self.btn_ent_screen.text = self.fix_text(final_name)
            self.btn_ent_screen.md_bg_color = (0.85, 0.42, 0, 1) if is_supp else (0, 0.55, 0.58, 1)
        if hasattr(self, 'prod_toolbar'):
            self.prod_toolbar.subtitle = f"{'Fournisseur' if is_supp else 'Client'} : {self.fix_text(final_name)}"
        self.recalculate_cart_prices()
        if getattr(self, 'entity_dialog', None):
            self.entity_dialog.dismiss()
        if getattr(self, 'pending_entity_next_action', None):
            action = self.pending_entity_next_action
            self.pending_entity_next_action = None
            action()

    def open_entity_manager(self, entity_type: str):
        self.current_entity_type_mgmt = entity_type
        self.current_entity_sort = 'name'
        if getattr(self, '_entity_search_event', None):
            self._entity_search_event.cancel()
            self._entity_search_event = None
        self._mgmt_search_seq = getattr(self, '_mgmt_search_seq', 0) + 1
        seq = self._mgmt_search_seq
        if self.is_server_reachable:
            self.fetch_entities(entity_type)
        else:
            key = 'clients' if entity_type == 'account' else 'suppliers'
            if self.cache_store.exists(key):
                data = self.cache_store.get(key).get('data', [])
                if entity_type == 'account':
                    self.all_clients = data
                else:
                    self.all_suppliers = data

        content = MDBoxLayout(
            orientation='vertical',
            spacing=dp(10),
            size_hint_y=None,
            height=min(dp(595), Window.height * 0.82),
            padding=[0, dp(2), 0, 0],
        )
        search_row = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint=(1, None), height=dp(50))
        search_card = MDCard(
            orientation='horizontal',
            size_hint_x=1,
            radius=[12],
            elevation=0,
            md_bg_color=(0.95, 0.96, 0.98, 1),
            line_color=(0.86, 0.88, 0.93, 1),
            line_width=1,
            padding=[dp(12), 0, dp(8), 0],
        )
        self.entity_search = SmartTextField(
            hint_text='Rechercher par nom ou tél...',
            mode='line',
            line_color_normal=(0, 0, 0, 0),
            line_color_focus=(0, 0, 0, 0),
            icon_right='magnify',
            pos_hint={'center_y': 0.5},
        )
        self.entity_search.bind(text=lambda inst, text: self.filter_entities_for_manager(text))
        search_card.add_widget(self.entity_search)

        self.btn_sort_entity = self._ui_icon_pill(
            'sort-alphabetical-variant',
            (0.94, 0.95, 0.97, 1),
            (0.2, 0.2, 0.25, 1),
            on_release=self.toggle_entity_sort,
            size_dp=48,
            radius=12,
            icon_size='22sp',
            border_color=(0.86, 0.88, 0.93, 1),
        )
        search_row.add_widget(search_card)
        search_row.add_widget(self.btn_sort_entity)
        content.add_widget(search_row)

        self.rv_mgmt_entity = MgmtEntityRecycleView()
        self.rv_mgmt_entity.size_hint_y = 1
        content.add_widget(self.rv_mgmt_entity)

        btns = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint=(1, None), height=dp(48))
        btns.add_widget(
            self._ui_card_btn(
                'FERMER',
                (0.92, 0.93, 0.95, 1),
                text_color=(0.35, 0.35, 0.4, 1),
                size_hint_x=0.35,
                on_release=lambda *a: self.mgmt_dialog.dismiss() if getattr(self, 'mgmt_dialog', None) else None,
            )
        )
        btns.add_widget(
            self._ui_card_btn(
                'AJOUTER NOUVEAU',
                (0.0, 0.62, 0.25, 1),
                icon='account-plus-outline',
                size_hint_x=0.65,
                font_size='14sp',
                elevation=1,
                on_release=lambda x: self.show_add_edit_entity_dialog(None),
            )
        )
        content.add_widget(btns)

        self.mgmt_dialog = MDDialog(
            title='Gestion Clients' if entity_type == 'account' else 'Gestion Fournisseurs',
            type='custom',
            content_cls=content,
            size_hint=(0.96, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.mgmt_dialog)
        self.mgmt_dialog.open()
        source = self.all_clients if entity_type == 'account' else self.all_suppliers
        self.populate_entity_manager_list(source, search_seq=seq)

    def toggle_entity_sort(self, instance):
        if getattr(self, 'current_entity_sort', 'name') == 'name':
            self.current_entity_sort = 'balance'
            instance._ico.icon = 'sort-numeric-descending'
            instance.md_bg_color = (0.8, 0.9, 1, 1)
            self.notify('Tri : Par solde décroissant', 'info')
        else:
            self.current_entity_sort = 'name'
            instance._ico.icon = 'sort-alphabetical-variant'
            instance.md_bg_color = (0.94, 0.95, 0.97, 1)
            self.notify('Tri : Alphabétique (A-Z)', 'info')
        self.filter_entities_for_manager(self.entity_search.get_value() if hasattr(self, 'entity_search') else '')

    def filter_entities_for_manager(self, text_arg: str):
        query = self.entity_search.get_value() if hasattr(self, 'entity_search') else text_arg
        if self._entity_search_event:
            self._entity_search_event.cancel()
        self._mgmt_search_seq = getattr(self, '_mgmt_search_seq', 0) + 1
        seq = self._mgmt_search_seq
        source_copy = list(self.all_clients if self.current_entity_type_mgmt == 'account' else self.all_suppliers)
        self._entity_search_event = Clock.schedule_once(
            lambda dt, q=query, s=source_copy, sq=seq: threading.Thread(target=self._mgmt_search_worker, args=(q, s, sq), daemon=True).start(),
            0.25,
        )

    def _mgmt_search_worker(self, text: str, source_list=None, search_seq: int = 0):
        if search_seq and search_seq != getattr(self, '_mgmt_search_seq', 0):
            return
        source = source_list if source_list is not None else list(self.all_clients if self.current_entity_type_mgmt == 'account' else self.all_suppliers)
        if not text or not str(text).strip():
            self.populate_entity_manager_list(source, search_seq=search_seq)
            return
        txt = str(text).lower().strip()
        filtered = [e for e in source if txt in str(e.get('name', '')).lower() or txt in str(e.get('phone', '')).lower()]
        if search_seq and search_seq != getattr(self, '_mgmt_search_seq', 0):
            return
        self.populate_entity_manager_list(filtered, search_seq=search_seq)

    @mainthread
    def populate_entity_manager_list(self, entities: list, search_seq: int = 0):
        if search_seq and search_seq != getattr(self, '_mgmt_search_seq', 0):
            return
        if not getattr(self, 'mgmt_dialog', None) or not self.mgmt_dialog.parent:
            return
        visible_entities = [e for e in entities if not ServerProtocol.is_default_entity_name(e.get('name', ''))]
        if getattr(self, 'current_entity_sort', 'name') == 'balance':
            sorted_entities = sorted(visible_entities, key=lambda x: FinancialEngine.to_decimal(x.get('balance', 0)), reverse=True)
        else:
            sorted_entities = sorted(visible_entities, key=lambda x: str(x.get('name', '')).lower())

        self._mgmt_seq = getattr(self, '_mgmt_seq', 0) + 1
        self.mgmt_list_source = sorted_entities
        self.mgmt_page_offset = 0
        self.is_loading_more_mgmt = False
        if getattr(self, 'rv_mgmt_entity', None):
            self.rv_mgmt_entity.loading_lock = False
            self.rv_mgmt_entity.refresh_from_data()
        self.load_more_mgmt_entities(reset=True)

    def load_more_mgmt_entities(self, reset: bool = False):
        if getattr(self, 'is_loading_more_mgmt', False) and not reset:
            return
        if reset:
            self.mgmt_page_offset = 0
            self.is_loading_more_mgmt = False
            if getattr(self, 'rv_mgmt_entity', None):
                self.rv_mgmt_entity.loading_lock = False
                self.rv_mgmt_entity.scroll_y = 1.0
                self.rv_mgmt_entity.data = []

        src = getattr(self, 'mgmt_list_source', [])
        total_items = len(src)
        if self.mgmt_page_offset >= total_items:
            self.is_loading_more_mgmt = False
            if getattr(self, 'rv_mgmt_entity', None):
                self.rv_mgmt_entity.loading_lock = False
            return

        self.is_loading_more_mgmt = True
        start = self.mgmt_page_offset
        batch_size = getattr(self, 'batch_size', 50)
        end = min(start + batch_size, total_items)
        batch = src[start:end]
        seq = getattr(self, '_mgmt_seq', 0)
        threading.Thread(
            target=self._process_mgmt_entity_batch,
            args=(batch, reset, len(batch), seq),
            daemon=True,
        ).start()

    def _process_mgmt_entity_batch(self, batch: list, reset: bool, batch_len: int, seq: int):
        rv_data = []
        for e in batch:
            try:
                name = e.get('name', '')
                if ServerProtocol.is_default_entity_name(name):
                    continue
                bal = FinancialEngine.to_decimal(e.get('balance', 0))
                col_hex = 'D50000' if bal > 0 else '00C853'
                rv_data.append({
                    'raw_name': name,
                    'balance_text': f'Solde : [color={col_hex}][b]{FinancialEngine.format_money(bal)}[/b][/color]',
                    'bg_color': [1, 1, 1, 1],
                    'raw_data': e,
                })
            except Exception:
                continue
        self._append_mgmt_entities_to_rv(rv_data, reset, batch_len, seq)

    @mainthread
    def _append_mgmt_entities_to_rv(self, new_data: list, reset: bool, consumed_len: int, seq: int):
        if seq != getattr(self, '_mgmt_seq', 0):
            return
        if not getattr(self, 'rv_mgmt_entity', None) or not getattr(self, 'mgmt_dialog', None) or not self.mgmt_dialog.parent:
            self.is_loading_more_mgmt = False
            return
        if reset:
            self.mgmt_page_offset = consumed_len
        else:
            self.mgmt_page_offset += consumed_len
        self._preserve_rv_scroll_on_append(self.rv_mgmt_entity, new_data, reset)
        self.is_loading_more_mgmt = False

    def start_direct_payment_from_manager(self, entity: dict):
        self.selected_entity = entity
        self.current_mode = 'client_payment' if self.current_entity_type_mgmt == 'account' else 'supplier_payment'
        self.editing_transaction_key = None
        self.current_editing_server_id = None
        self.current_editing_date = None
        self.temp_note = ''
        self.show_simple_payment_dialog()

    def open_entity_edit_menu(self, entity: dict):
        if getattr(self, 'options_dialog', None):
            try:
                self.options_dialog.dismiss()
            except Exception:
                pass
        gps_data = entity.get('gps_location', '') or (f"{entity.get('lat')},{entity.get('lon')}" if entity.get('lat') and entity.get('lon') else '')
        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, adaptive_height=True, padding=[dp(2), dp(6), dp(2), dp(2)])

        content.add_widget(
            self._ui_card_btn(
                'Localiser (Maps)',
                (0.08, 0.62, 0.28, 1) if gps_data else (0.72, 0.74, 0.78, 1),
                icon='google-maps',
                font_size='15sp',
                on_release=lambda x: [self.options_dialog.dismiss(), self.open_client_location(gps_data)],
            )
        )

        row = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint=(1, None), height=dp(46))
        row.add_widget(
            self._ui_card_btn(
                'Modifier',
                (0.1, 0.45, 0.85, 1),
                icon='pencil-outline',
                size_hint_x=0.5,
                height=46,
                on_release=lambda x: [self.options_dialog.dismiss(), self.show_add_edit_entity_dialog(entity)],
            )
        )
        row.add_widget(
            self._ui_card_btn(
                'Supprimer',
                (1, 0.93, 0.93, 1),
                text_color=(0.85, 0.12, 0.12, 1),
                icon='trash-can-outline',
                size_hint_x=0.5,
                height=46,
                border_color=(0.88, 0.22, 0.22, 1),
                on_release=lambda x: self.confirm_delete_entity(entity),
            )
        )
        content.add_widget(row)

        content.add_widget(
            self._ui_card_btn(
                'FERMER',
                (0.92, 0.93, 0.95, 1),
                text_color=(0.35, 0.35, 0.4, 1),
                height=44,
                on_release=lambda *a: self.options_dialog.dismiss() if getattr(self, 'options_dialog', None) else None,
            )
        )

        self.options_dialog = MDDialog(
            title=self.fix_text(entity['name']),
            type='custom',
            content_cls=content,
            size_hint=(0.90, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.options_dialog)
        self.options_dialog.open()

    def open_client_location(self, location_data: str):
        loc = str(location_data or '').strip()
        if not loc:
            self.notify('Aucune position GPS enregistrée', 'error')
            return
        url = loc if any(k in loc for k in ('http', 'waze', 'geo:')) else f'https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(loc)}'
        try:
            webbrowser.open(url)
            self.notify('Ouverture de Google Maps...', 'info')
        except Exception as exc:
            self.notify(f'Erreur : {exc}', 'error')

    def show_add_edit_entity_dialog(self, entity=None):
        if not self.is_server_reachable:
            self._ui_info_dialog(title='Hors Ligne', message='Gestion des fiches impossible en mode hors ligne.', icon='wifi-off', markup=False)
            return

        is_edit = entity is not None
        is_client = self.current_entity_type_mgmt == 'account'
        dlg_title = (
            ('Modifier Client' if is_edit else 'Nouveau Client')
            if is_client
            else ('Modifier Fournisseur' if is_edit else 'Nouveau Fournisseur')
        )
        val_gps = entity.get('gps_location', '') if is_edit else ''
        old_lat = str(entity.get('lat', '')).strip() if is_edit else ''
        old_lon = str(entity.get('lon', '')).strip() if is_edit else ''
        display_cat = ServerProtocol.to_ui_price_category(entity.get('price_category', 'Détail') if is_edit else 'Détail')

        wrapper = MDBoxLayout(
            orientation='vertical',
            spacing=dp(10),
            size_hint_y=None,
            height=min(dp(600), Window.height * 0.82),
            padding=[0, dp(2), 0, 0],
        )
        scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
        main_box = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(10), padding=[0, dp(2), dp(2), dp(6)])

        card_info = self._ui_section_card((1, 1, 1, 1), (0.88, 0.90, 0.94, 1), 'account-box-outline', 'Identité')
        f_name = SmartTextField(text=entity.get('name', '') if is_edit else '', hint_text='Nom Complet *', required=True, icon_right='account')
        f_activity = SmartTextField(text=entity.get('activity', '') if is_edit else '', hint_text='Activité', icon_right='briefcase')
        card_info.add_widget(f_name)
        card_info.add_widget(f_activity)
        main_box.add_widget(card_info)

        card_contact = self._ui_section_card((0.96, 0.98, 1, 1), (0.82, 0.89, 0.97, 1), 'card-account-phone-outline', 'Coordonnées & GPS')

        phone_ref = [None]

        def _phone_input_filter(substring, from_undo):
            clean = ''.join(ch for ch in str(substring) if ch in '0123456789+- /()')
            if not clean:
                return ''
            cur_len = len(phone_ref[0].get_value()) if phone_ref[0] is not None else 0
            remaining = max(0, 50 - cur_len)
            return clean[:remaining]

        f_phone = SmartTextField(
            text=entity.get('phone', '') if is_edit else '',
            hint_text='Téléphone',
            input_filter=_phone_input_filter,
            input_type='tel',
            icon_right='phone',
        )
        phone_ref[0] = f_phone
        f_address = SmartTextField(text=entity.get('address', '') if is_edit else '', hint_text='Adresse', icon_right='map-marker')
        f_email = SmartTextField(text=entity.get('email', '') if is_edit else '', hint_text='Email', icon_right='email')
        gps_box = MDBoxLayout(orientation='horizontal', spacing=dp(6), adaptive_height=True)
        f_gps = SmartTextField(text=val_gps, hint_text='Lien GPS (Google Maps)', icon_right='google-maps', size_hint_x=1)
        gps_box.add_widget(f_gps)
        gps_box.add_widget(
            self._ui_icon_pill(
                'content-paste',
                (0.90, 0.95, 1, 1),
                self.theme_cls.primary_color,
                on_release=lambda x: f_gps.set_raw_value(Clipboard.paste()),
                size_dp=38,
                icon_size='19sp',
            )
        )
        for w in (f_phone, f_address, gps_box, f_email):
            card_contact.add_widget(w)
        main_box.add_widget(card_contact)

        f_price_cat = MDTextField(text=display_cat, hint_text='Catégorie de Prix', readonly=True, icon_right='menu-down')
        f_price_cat.bind(on_touch_down=lambda inst, t: (self.show_price_cat_selector(inst), True)[1] if inst.collide_point(*t.pos) else False)
        if is_client:
            card_comm = self._ui_section_card((1, 0.98, 0.94, 1), (0.94, 0.87, 0.76, 1), 'store-cog-outline', 'Commercial', icon_color=(0.8, 0.45, 0, 1))
            card_comm.add_widget(f_price_cat)
            main_box.add_widget(card_comm)

        card_fisc = self._ui_section_card((0.97, 0.97, 0.98, 1), (0.88, 0.89, 0.92, 1), 'file-document-multiple-outline', 'Information Fiscale')
        f_rc = SmartTextField(text=entity.get('rc', '') if is_edit else '', hint_text='N° RC')
        f_nif = SmartTextField(text=entity.get('nif', '') if is_edit else '', hint_text='N.I.F')
        f_nis = SmartTextField(text=entity.get('nis', '') if is_edit else '', hint_text='N.I.S')
        f_nai = SmartTextField(text=entity.get('nai', '') if is_edit else '', hint_text='N.A.I')
        f_rib = SmartTextField(text=entity.get('rib', '') if is_edit else '', hint_text='R.I.B')
        for w in (f_rc, f_nif, f_nis, f_nai, f_rib):
            card_fisc.add_widget(w)
        main_box.add_widget(card_fisc)

        scroll.add_widget(main_box)
        wrapper.add_widget(scroll)

        def _save(x):
            name_val = f_name.get_value().strip()
            if not name_val:
                f_name.error = True
                self.notify('Nom obligatoire', 'error')
                return
            phone_val = f_phone.get_value().strip()
            if phone_val and not re.fullmatch(r'[0-9+\-\s/()]{1,50}', phone_val):
                f_phone.error = True
                self.notify('Téléphone invalide : chiffres et + - / uniquement', 'error')
                return
            cat_server = ServerProtocol.to_server_price_category(f_price_cat.text) if is_client else ServerProtocol.PRICE_CAT_DETAIL
            raw_gps = f_gps.get_value().strip()
            gps_txt, lat_val, lon_val = '', '', ''
            if raw_gps:
                m = re.search(r'(https?://[^\s]+)', raw_gps)
                gps_txt = m.group(1) if m else raw_gps
                if is_edit and raw_gps == val_gps and old_lat and old_lon:
                    lat_val, lon_val = old_lat, old_lon

            payload = {
                'action': 'update' if is_edit else 'add',
                'type': self.current_entity_type_mgmt,
                'name': name_val,
                'phone': phone_val,
                'address': f_address.get_value().strip(),
                'gps_location': gps_txt,
                'lat': lat_val,
                'lon': lon_val,
                'activity': f_activity.get_value().strip(),
                'email': f_email.get_value().strip(),
                'price_category': cat_server,
                'rc': f_rc.get_value().strip(),
                'nif': f_nif.get_value().strip(),
                'nis': f_nis.get_value().strip(),
                'nai': f_nai.get_value().strip(),
                'rib': f_rib.get_value().strip(),
                'id': entity.get('id') if is_edit else None,
            }

            def _on_ok(req, res):
                if isinstance(res, dict) and res.get('status') == 'success':
                    if getattr(self, 'ae_dialog', None):
                        self.ae_dialog.dismiss()
                    self.notify('Opération réussie', 'success')
                    self.fetch_entities(self.current_entity_type_mgmt)
                else:
                    msg = ServerProtocol.translate_server_error_fr(res.get('message', '') if isinstance(res, dict) else '')
                    self.show_server_error_dialog('Refus du serveur', msg)

            def _on_fail(req, err):
                _, msg = ApiClient.extract_error_message(req, err)
                self.show_server_error_dialog('Erreur serveur', msg)

            UrlRequest(
                f'{self.api_base}/api/manage_entity',
                req_body=json.dumps(payload),
                method='POST',
                on_success=_on_ok,
                on_failure=_on_fail,
                on_error=_on_fail,
            )

        btns = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint=(1, None), height=dp(48))
        btns.add_widget(self._ui_card_btn('ANNULER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), size_hint_x=0.35, on_release=lambda *a: self.ae_dialog.dismiss() if getattr(self, 'ae_dialog', None) else None))
        btns.add_widget(self._ui_card_btn('ENREGISTRER', (0.0, 0.62, 0.25, 1), icon='check-circle-outline', size_hint_x=0.65, font_size='15sp', elevation=1, on_release=_save))
        wrapper.add_widget(btns)

        self.ae_dialog = MDDialog(
            title=dlg_title,
            type='custom',
            content_cls=wrapper,
            size_hint=(0.96, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.ae_dialog)
        self.ae_dialog.open()
        Clock.schedule_once(lambda dt: setattr(f_name, 'focus', True), 0.3)

    def show_price_cat_selector(self, text_field_instance):
        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, adaptive_height=True, padding=[dp(4), dp(6), dp(4), dp(4)])
        for cat, col in (
            ('Détail', (0.0, 0.55, 0.58, 1)),
            ('Demi-Gros', (0.9, 0.52, 0.0, 1)),
            ('Gros', (0.48, 0.1, 0.58, 1)),
        ):
            content.add_widget(
                self._ui_card_btn(
                    cat,
                    col,
                    icon='tag-outline',
                    height=46,
                    font_size='15sp',
                    elevation=1,
                    on_release=lambda x, v=cat: [setattr(text_field_instance, 'text', v), self.cat_dialog.dismiss()],
                )
            )
        self.cat_dialog = MDDialog(title='Catégorie de Prix', type='custom', content_cls=content, size_hint=(0.82, None), radius=[18, 18, 18, 18])
        self._fit_dialog(self.cat_dialog)
        self.cat_dialog.open()

    def confirm_delete_entity(self, entity: dict):
        if getattr(self, 'options_dialog', None):
            self.options_dialog.dismiss()
        if not self.is_server_reachable:
            self._ui_info_dialog(title='Hors Ligne', message='Suppression impossible en mode hors ligne.', icon='wifi-off', markup=False)
            return

        def _do_delete():
            payload = {'action': 'delete', 'id': entity['id'], 'type': self.current_entity_type_mgmt}

            def _on_ok(req, res):
                if isinstance(res, dict) and res.get('status') == 'success':
                    self.notify(res.get('message', 'Compte supprimé'), 'success')
                    self.fetch_entities(self.current_entity_type_mgmt)
                else:
                    msg = ServerProtocol.translate_server_error_fr(res.get('message', '') if isinstance(res, dict) else '')
                    self.show_server_error_dialog('Suppression impossible', msg)

            def _on_fail(req, err):
                _, msg = ApiClient.extract_error_message(req, err)
                self.show_server_error_dialog('Suppression impossible', msg)

            UrlRequest(f'{self.api_base}/api/manage_entity', req_body=json.dumps(payload), method='POST', on_success=_on_ok, on_failure=_on_fail, on_error=_on_fail)

        self.del_conf_dialog = self._ui_confirm_dialog(
            title='Confirmation',
            message=f"Voulez-vous vraiment supprimer {self.fix_text(entity['name'])} ?\nCette action est irréversible.",
            confirm_text='SUPPRIMER',
            icon='account-remove-outline',
            confirm_icon='trash-can-outline',
            on_confirm=_do_delete,
        )

    def show_simple_payment_dialog(self, amount=None):
        if not self.selected_entity:
            return
        self.temp_note = ''
        is_client = self.current_mode in ('client_payment', 'client_pay')
        title = 'Versement Client' if is_client else 'Règlement Fournisseur'
        theme_col = (0.0, 0.62, 0.25, 1) if is_client else (0.85, 0.42, 0.0, 1)
        soft_bg = (0.95, 0.99, 0.96, 1) if is_client else (1.0, 0.97, 0.93, 1)

        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, adaptive_height=True, padding=[dp(2), dp(6), dp(2), dp(2)])

        header_box = MDBoxLayout(orientation='vertical', size_hint_y=None, adaptive_height=True, spacing=dp(2))
        lbl_ent = self._ui_wrap_label(self.fix_text(self.selected_entity['name']), font_style='H6', halign='center', bold=True, theme_color='Primary', min_h=26)
        lbl_ent.max_lines = 2
        header_box.add_widget(lbl_ent)
        if 'balance' in self.selected_entity:
            cur_bal = FinancialEngine.to_decimal(self.selected_entity.get('balance', 0))
            bal_col = (0.82, 0.1, 0.1, 1) if cur_bal > 0 else (0.0, 0.6, 0.2, 1)
            header_box.add_widget(MDLabel(text=f'Solde actuel : {FinancialEngine.format_money(cur_bal)}', halign='center', font_style='Caption', bold=True, theme_text_color='Custom', text_color=bal_col, size_hint_y=None, height=dp(18)))
        content.add_widget(header_box)

        val_str = FinancialEngine.format_qty(amount) if amount else ''
        amount_card = MDCard(orientation='vertical', size_hint=(1, None), height=dp(92), radius=[14], elevation=0, md_bg_color=soft_bg, line_color=theme_col, line_width=1.3, padding=[dp(14), dp(8), dp(14), dp(8)])
        self.txt_simple_amount = NoMenuTextField(
            text=val_str,
            hint_text='Montant (DA)',
            font_size='38sp',
            halign='center',
            readonly=True,
            mode='line',
            line_color_normal=(0, 0, 0, 0),
            line_color_focus=(0, 0, 0, 0),
            pos_hint={'center_y': 0.5},
        )
        self.txt_simple_amount.theme_text_color = 'Custom'
        self.txt_simple_amount.get_value = lambda: self.txt_simple_amount.text

        def _sync_amount_color():
            is_neg = self.txt_simple_amount.text.startswith('-')
            col = (0.82, 0.1, 0.1, 1) if is_neg else (0.08, 0.1, 0.12, 1)
            self.txt_simple_amount.text_color_normal = col
            self.txt_simple_amount.text_color_focus = col

        _sync_amount_color()
        amount_card.add_widget(self.txt_simple_amount)
        content.add_widget(amount_card)

        def _bkspc(x=None):
            if self.txt_simple_amount.text:
                self.txt_simple_amount.text = self.txt_simple_amount.text[:-1]
            _sync_amount_color()

        def _clear_all(x=None):
            self.txt_simple_amount.text = ''
            _sync_amount_color()

        def _digit(d: str):
            cur_txt = self.txt_simple_amount.text
            if d == '.':
                if '.' not in cur_txt:
                    self.txt_simple_amount.text = '0.' if not cur_txt else ('-0.' if cur_txt == '-' else f'{cur_txt}.')
            elif d == '-':
                self.txt_simple_amount.text = cur_txt[1:] if cur_txt.startswith('-') else f'-{cur_txt}'
            elif cur_txt == '0':
                self.txt_simple_amount.text = d
            elif cur_txt == '-0':
                self.txt_simple_amount.text = f'-{d}'
            else:
                self.txt_simple_amount.text = cur_txt + d
            _sync_amount_color()

        tools_row = MDBoxLayout(orientation='horizontal', size_hint=(1, None), height=dp(42), spacing=dp(8))
        if not self.editing_transaction_key:
            self.btn_note_icon = self._ui_card_btn(
                'Note',
                (0, 0.6, 0.2, 1) if self.temp_note else (0.22, 0.24, 0.28, 1),
                icon='note-edit-outline',
                size_hint_x=0.52,
                height=42,
                radius=10,
                on_release=self.open_note_input,
            )
            tools_row.add_widget(self.btn_note_icon)
        btn_clear = self._ui_card_btn(
            'C',
            (0.92, 0.93, 0.95, 1),
            text_color=(0.25, 0.25, 0.3, 1),
            size_hint_x=0.24 if not self.editing_transaction_key else 0.5,
            height=42,
            radius=10,
            font_size='18sp',
            on_release=_clear_all,
        )
        btn_del = MDCard(
            size_hint_x=0.24 if not self.editing_transaction_key else 0.5,
            size_hint_y=None,
            height=dp(42),
            radius=[10],
            elevation=0,
            md_bg_color=(0.9, 0.15, 0.15, 1),
            ripple_behavior=True,
            on_release=_bkspc,
        )
        del_fl = MDFloatLayout()
        del_fl.add_widget(MDIcon(icon='backspace-outline', theme_text_color='Custom', text_color=(1, 1, 1, 1), font_size='22sp', size_hint=(None, None), size=(dp(24), dp(24)), halign='center', valign='middle', pos_hint={'center_x': 0.5, 'center_y': 0.5}))
        btn_del.add_widget(del_fl)
        tools_row.add_widget(btn_clear)
        tools_row.add_widget(btn_del)
        content.add_widget(tools_row)

        grid_h = min(dp(236), max(dp(188), Window.height * 0.29))
        grid = MDGridLayout(cols=3, spacing=dp(8), size_hint=(1, None), height=grid_h)
        for key in ('7', '8', '9', '4', '5', '6', '1', '2', '3', '-', '0', '.'):
            if key == '-':
                btn = MDCard(
                    orientation='vertical',
                    md_bg_color=(1, 0.89, 0.89, 1),
                    line_color=(0.92, 0.62, 0.62, 1),
                    line_width=1,
                    elevation=1,
                    radius=[12],
                    ripple_behavior=True,
                    padding=[dp(4), dp(6), dp(4), dp(6)],
                    spacing=dp(2),
                    on_release=lambda x, k=key: _digit(k),
                )
                btn.add_widget(MDBoxLayout())
                btn.add_widget(MDIcon(icon='minus-thick', font_size='22sp', size_hint=(None, None), size=(dp(24), dp(24)), halign='center', valign='middle', pos_hint={'center_x': 0.5}, theme_text_color='Custom', text_color=(0.8, 0, 0, 1)))
                btn.add_widget(MDLabel(text='Crédit Initial', font_style='Caption', bold=True, halign='center', theme_text_color='Custom', text_color=(0.8, 0, 0, 1), adaptive_height=True))
                btn.add_widget(MDBoxLayout())
            else:
                btn = MDCard(
                    md_bg_color=(0.97, 0.97, 0.98, 1),
                    line_color=(0.88, 0.89, 0.92, 1),
                    line_width=1,
                    elevation=1,
                    radius=[12],
                    ripple_behavior=True,
                    on_release=lambda x, k=key: _digit(k),
                )
                btn.add_widget(MDLabel(text=key, halign='center', valign='middle', font_size='25sp', bold=True, theme_text_color='Custom', text_color=(0.12, 0.14, 0.18, 1)))
            grid.add_widget(btn)
        content.add_widget(grid)

        btns = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint=(1, None), height=dp(52), padding=[0, dp(4), 0, 0])
        btns.add_widget(self._ui_card_btn('ANNULER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), size_hint_x=0.34, height=52, on_release=lambda x: self.simple_pay_dialog.dismiss()))
        btns.add_widget(self._ui_card_btn('VALIDER', theme_col, icon='check-circle-outline', size_hint_x=0.66, height=52, font_size='16sp', elevation=2, on_release=self.submit_simple_payment))
        content.add_widget(btns)

        self.simple_pay_dialog = MDDialog(
            title=title,
            type='custom',
            content_cls=content,
            size_hint=(0.94, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )

        def _on_simple_pay_dismiss(*_):
            if getattr(self, '_submitting_simple_payment', False):
                return
            self._edit_return_context = None
            self.editing_transaction_key = None
            self.current_editing_server_id = None
            self.current_editing_date = None

        self.simple_pay_dialog.bind(on_dismiss=_on_simple_pay_dismiss)
        self._fit_dialog(self.simple_pay_dialog)
        self.simple_pay_dialog.open()

    def open_note_input(self, instance):
        if getattr(self, 'note_dialog', None):
            try:
                self.note_dialog.dismiss()
            except Exception:
                pass
        content = MDBoxLayout(orientation='vertical', spacing=dp(12), size_hint_y=None, adaptive_height=True, padding=[0, dp(4), 0, 0])
        note_card = MDCard(orientation='vertical', size_hint=(1, None), height=dp(70), radius=[12], elevation=0, md_bg_color=(0.96, 0.97, 0.99, 1), line_color=(0.86, 0.88, 0.93, 1), line_width=1, padding=[dp(12), dp(4)])
        note_field = SmartTextField(text=self.temp_note, hint_text='Entrez une note (optionnel)', icon_right='note-text-outline', pos_hint={'center_y': 0.5})
        note_card.add_widget(note_field)
        content.add_widget(note_card)

        def _save_note(x):
            self.temp_note = note_field.get_value().strip()
            if getattr(self, 'btn_note_icon', None):
                self.btn_note_icon.md_bg_color = (0, 0.6, 0.2, 1) if self.temp_note else (0.22, 0.24, 0.28, 1)
            self.note_dialog.dismiss()

        def _clear_note(x):
            self.temp_note = ''
            if getattr(self, 'btn_note_icon', None):
                self.btn_note_icon.md_bg_color = (0.22, 0.24, 0.28, 1)
            self.note_dialog.dismiss()

        btns = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint=(1, None), height=dp(46))
        btns.add_widget(self._ui_card_btn('ANNULER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), size_hint_x=0.35, height=46, on_release=lambda x: self.note_dialog.dismiss()))
        btns.add_widget(self._ui_icon_pill('trash-can-outline', (1, 0.93, 0.93, 1), (0.82, 0.14, 0.14, 1), on_release=_clear_note, border_color=(0.94, 0.78, 0.78, 1), size_dp=46, radius=12))
        btns.add_widget(self._ui_card_btn('OK', (0.0, 0.62, 0.25, 1), icon='check-circle-outline', size_hint_x=0.65, height=46, elevation=1, on_release=_save_note))
        content.add_widget(btns)

        self.note_dialog = MDDialog(title='Ajouter une note', type='custom', content_cls=content, size_hint=(0.92, None), radius=[18, 18, 18, 18], buttons=[])
        self._fit_dialog(self.note_dialog)
        self.note_dialog.open()
        Clock.schedule_once(lambda dt: setattr(note_field, 'focus', True), 0.25)

    def submit_simple_payment(self, x):
        now = time.time()
        if now - self._last_click_time < 1.0 or self.is_transaction_in_progress:
            return
        self._last_click_time = now
        self.is_transaction_in_progress = True

        amt_dec = FinancialEngine.quantize_money(self.txt_simple_amount.get_value())
        if amt_dec == 0 or abs(amt_dec) >= MAX_AMOUNT_LIMIT:
            self.is_transaction_in_progress = False
            self.notify('Montant invalide ou hors limites.', 'error')
            return

        edit_ctx = getattr(self, '_edit_return_context', None)
        self._edit_return_context = None
        self._submitting_simple_payment = True
        if getattr(self, 'simple_pay_dialog', None):
            self.simple_pay_dialog.dismiss()
        self._submitting_simple_payment = False

        base_type = 'client_pay' if self.current_mode in ('client_payment', 'client_pay') else 'supplier_pay'
        if base_type == 'supplier_pay':
            custom_note = 'Règlement' if amt_dec >= 0 else 'Crédit'
        else:
            custom_note = 'Versement' if amt_dec >= 0 else 'Crédit'

        server_id_to_update = None
        if self.editing_transaction_key == 'SERVER_EDIT_MODE':
            server_id_to_update = self.current_editing_server_id
        elif self.editing_transaction_key and self.offline_store.exists(self.editing_transaction_key):
            old_item = self.offline_store.get(self.editing_transaction_key)
            if old_item.get('synced') and old_item.get('order_data', {}).get('server_id'):
                server_id_to_update = old_item['order_data']['server_id']

        final_ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        if server_id_to_update and self.current_editing_date:
            final_ts = str(self.current_editing_date).split('.')[0]

        note_to_send = self.temp_note if getattr(self, 'temp_note', '') else self.current_user_name
        self.temp_note = ''
        data = {
            'entity_id': self.selected_entity['id'],
            'amount': float(amt_dec),
            'type': base_type,
            'custom_label': custom_note,
            'user_name': self.current_user_name,
            'note': note_to_send,
            'is_simple_payment': True,
            'timestamp': final_ts,
            'server_id': server_id_to_update,
        }
        self.current_editing_server_id = None
        self.current_editing_date = None

        def _finish():
            self.is_transaction_in_progress = False
            self._maybe_print_bt_receipt(data)

        def _offline_fallback():
            self.save_to_history(data, synced=False)
            self.update_local_entity_balance(data['entity_id'], -float(amt_dec))
            if getattr(self, 'mgmt_dialog', None) and self.mgmt_dialog.parent:
                self.populate_entity_manager_list(self.all_clients if base_type == 'client_pay' else self.all_suppliers)
            self.notify('Enregistré localement (hors ligne).', 'warning')
            _finish()

        if self.is_server_reachable:
            def _on_ok(req, res):
                if isinstance(res, dict) and res.get('status') == 'error':
                    self.is_transaction_in_progress = False
                    self.show_server_error_dialog('Opération refusée', ServerProtocol.translate_server_error_fr(res.get('message', '')))
                    return
                if isinstance(res, dict):
                    if res.get('server_id'):
                        data['server_id'] = res['server_id']
                    if res.get('invoice_number'):
                        data['invoice_number'] = res['invoice_number']
                self.save_to_history(data, synced=True)
                self.notify('Modifié avec succès' if server_id_to_update else 'Enregistré avec succès', 'success')
                self.fetch_entities('account' if base_type == 'client_pay' else 'supplier')
                self.fetch_dashboard_stats()
                self.fetch_admin_stats()
                _finish()
                if edit_ctx:
                    self._reopen_after_edit(edit_ctx, data.get('server_id') or server_id_to_update, data)

            def _on_fail(req, err):
                is_biz, msg = ApiClient.extract_error_message(req, err)
                if is_biz:
                    self.is_transaction_in_progress = False
                    self.show_server_error_dialog('Opération refusée', msg)
                else:
                    _offline_fallback()

            UrlRequest(
                f'{self.api_base}/api/submit_payment',
                req_body=json.dumps(data),
                method='POST',
                on_success=_on_ok,
                on_failure=_on_fail,
                on_error=lambda r, e: _offline_fallback(),
            )
        else:
            _offline_fallback()

    def open_entity_history_dialog(self, entity: dict, initial_start=None, initial_end=None, initial_filter: str = 'ALL', initial_period_key: str = 'auj'):
        self.history_target_entity = entity
        self.current_eh_filter = initial_filter or 'ALL'
        content = MDBoxLayout(orientation='vertical', size_hint_y=None, height=min(dp(605), Window.height * 0.82), spacing=dp(10), padding=[0, dp(2), 0, 0])
        filter_card = MDCard(orientation='vertical', size_hint=(1, None), adaptive_height=True, radius=[12], elevation=0, md_bg_color=(0.96, 0.97, 0.99, 1), line_color=(0.88, 0.9, 0.94, 1), line_width=1, padding=dp(8), spacing=dp(8))

        tabs_container, self.eh_period_btns = self._ui_period_tabs(self.filter_entity_history_list, self.open_entity_history_date_picker)
        filter_card.add_widget(tabs_container)

        self.btn_eh_filter = MDCard(orientation='horizontal', size_hint=(1, None), height=dp(38), radius=[10], elevation=0, md_bg_color=(0.22, 0.24, 0.28, 1), ripple_behavior=True, padding=[dp(12), 0], spacing=dp(8), on_release=self.open_entity_history_filter_menu)
        self.btn_eh_filter.add_widget(MDIcon(icon='filter-variant', theme_text_color='Custom', text_color=(1, 1, 1, 1), font_size='18sp', size_hint_x=None, width=dp(20), pos_hint={'center_y': 0.5}))
        self.lbl_eh_filter = MDLabel(text='FILTRER PAR TYPE', halign='center', valign='middle', bold=True, font_size='12.5sp', max_lines=1, shorten=True, theme_text_color='Custom', text_color=(1, 1, 1, 1))
        self.btn_eh_filter.add_widget(self.lbl_eh_filter)
        self.btn_eh_filter.add_widget(MDIcon(icon='chevron-down', theme_text_color='Custom', text_color=(1, 1, 1, 1), font_size='20sp', size_hint_x=None, width=dp(20), pos_hint={'center_y': 0.5}))
        if self.current_eh_filter != 'ALL':
            self.btn_eh_filter.md_bg_color = (0, 0.55, 0.8, 1)
            self.lbl_eh_filter.text = f'FILTRE : {self.current_eh_filter}'
        filter_card.add_widget(self.btn_eh_filter)

        self.lbl_eh_period = MDLabel(text='', halign='center', font_style='Caption', bold=True, theme_text_color='Secondary', size_hint_y=None, height=dp(18))
        filter_card.add_widget(self.lbl_eh_period)
        content.add_widget(filter_card)

        self.rv_entity_history = HistoryRecycleView()
        self.rv_entity_history.size_hint_y = 1
        content.add_widget(self.rv_entity_history)
        content.add_widget(self._ui_card_btn('FERMER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), height=46, on_release=lambda *a: self.entity_hist_dialog.dismiss() if getattr(self, 'entity_hist_dialog', None) else None))

        self.entity_hist_dialog = MDDialog(
            title=self.fix_text(f"Historique : {entity['name']}"),
            type='custom',
            content_cls=content,
            size_hint=(0.96, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.entity_hist_dialog)
        self.entity_hist_dialog.open()
        if initial_period_key == 'custom' and initial_start:
            self.filter_entity_history_list('custom', initial_start, initial_end or initial_start)
        else:
            self.filter_entity_history_list(initial_period_key or 'auj')

    def open_entity_history_date_picker(self, instance):
        dp_dlg = MDDatePicker(mode='range')
        dp_dlg.bind(on_save=lambda inst, val, dr: self.filter_entity_history_list('custom', dr[0], dr[-1]) if dr else self.filter_entity_history_list('custom', val, val))
        dp_dlg.open()

    def open_entity_history_filter_menu(self, instance):
        is_supplier = self.current_entity_type_mgmt == 'supplier'
        if is_supplier:
            filters = [
                ('Tout', 'ALL'),
                ("Bon d'Achat (BA)", DOC_BA),
                ('Facture Achat (FF)', DOC_FF),
                ('Commande (DP)', DOC_DP),
                ('Retour Fourn. (RF)', DOC_RF),
                ("Bon d'Entrée (BE)", DOC_BE),
                ('Règlement Fourn.', 'PAY_SUPP'),
            ]
        elif self.is_seller_mode:
            filters = [
                ('Tout', 'ALL'),
                ('Bon de Vente (BV)', DOC_BV),
                ('Retour Client (RC)', DOC_RC),
                ('Versement Client', 'PAY_CLIENT'),
            ]
        else:
            filters = [
                ('Tout', 'ALL'),
                ('Bon de Vente (BV)', DOC_BV),
                ('Facture (FC)', DOC_FC),
                ('Proforma (FP)', DOC_FP),
                ('Retour Client (RC)', DOC_RC),
                ('Bon de Sortie (BS)', DOC_BS),
                ('Versement Client', 'PAY_CLIENT'),
            ]
        cur_code = getattr(self, 'current_eh_filter', 'ALL')
        options = [
            {
                'label': label,
                'code': code,
                'icon': 'filter-check' if code == 'ALL' else ('cash-plus' if code.startswith('PAY_') else DOC_VISUALS.get(code, {}).get('icon', 'file')),
                'color': (0.1, 0.45, 0.85, 1) if code == 'ALL' else ((0, 0.65, 0.25, 1) if code == 'PAY_CLIENT' else ((0.85, 0.42, 0, 1) if code == 'PAY_SUPP' else DOC_VISUALS.get(code, {}).get('color', (0.4, 0.45, 0.5, 1)))),
            }
            for label, code in filters
        ]
        self.hist_filter_dialog = self._ui_filter_menu('Filtrer par type', options, cur_code, self._apply_entity_history_filter)

    def _apply_entity_history_filter(self, code: str):
        self.current_eh_filter = code
        if getattr(self, 'btn_eh_filter', None) and getattr(self, 'lbl_eh_filter', None):
            if code == 'ALL':
                self.btn_eh_filter.md_bg_color = (0.22, 0.24, 0.28, 1)
                self.lbl_eh_filter.text = 'FILTRER PAR TYPE'
            else:
                self.btn_eh_filter.md_bg_color = (0, 0.55, 0.8, 1)
                self.lbl_eh_filter.text = f'FILTRE : {code}'
        s_d = getattr(self, '_eh_start_d', datetime.now().date())
        e_d = getattr(self, '_eh_end_d', datetime.now().date())
        self._process_entity_history_data(s_d, e_d)

    def filter_entity_history_list(self, filter_type=None, specific_date=None, specific_end_date=None):
        if not hasattr(self, 'rv_entity_history'):
            return
        today = datetime.now().date()
        start_d, end_d = today, today
        cal_lbl = 'CAL'
        active_k = filter_type or 'auj'

        if filter_type == 'custom' and specific_date:
            start_d, end_d = specific_date, (specific_end_date or specific_date)
            cal_lbl = start_d.strftime('%d/%m') if start_d == end_d else 'CAL'
        elif filter_type == 'hier':
            start_d = end_d = today - timedelta(days=1)
        elif filter_type == 'semaine':
            start_d = today - timedelta(days=(today.weekday() + 2) % 7)
        elif filter_type == 'mois':
            start_d = today.replace(day=1)
        else:
            active_k = 'auj'

        self._eh_period_key = active_k
        if getattr(self, 'eh_period_btns', None):
            self._activate_period_tab(self.eh_period_btns, active_k, cal_lbl)

        self._eh_start_d = start_d
        self._eh_end_d = end_d
        if getattr(self, 'lbl_eh_period', None):
            self.lbl_eh_period.text = f"Date : {start_d.strftime('%d/%m/%Y')}" if start_d == end_d else f"Du {start_d.strftime('%d/%m/%Y')} au {end_d.strftime('%d/%m/%Y')}"

        self.rv_entity_history.data = [{
            'type_str': 'Chargement...', 'ref_str': '', 'entity_str': 'Veuillez patienter',
            'date_str': '', 'amount_text': '', 'icon': 'timer-sand',
            'icon_color': [0.5, 0.5, 0.5, 1], 'bg_color': [1, 1, 1, 1],
            'is_local': False, 'raw_data': None,
        }]
        Clock.schedule_once(lambda dt: self._process_entity_history_data(start_d, end_d), 0.05)

    def _process_entity_history_data(self, start_date, end_date):
        if not self.is_server_reachable:
            self._eh_seq = getattr(self, '_eh_seq', 0) + 1
            self.eh_list_source = []
            self.eh_page_offset = 0
            self.is_loading_more_eh = False
            if getattr(self, 'rv_entity_history', None):
                self.rv_entity_history.loading_lock = False
                self._preserve_rv_scroll_on_append(
                    self.rv_entity_history,
                    [{
                        'type_str': 'Hors Ligne', 'ref_str': '', 'entity_str': 'Historique indisponible hors ligne',
                        'date_str': '', 'amount_text': '', 'icon': 'wifi-off',
                        'icon_color': [0.5, 0.5, 0.5, 1], 'bg_color': [1, 1, 1, 1],
                        'is_local': False, 'raw_data': None,
                    }],
                    reset=True,
                )
            return

        self._eh_seq = getattr(self, '_eh_seq', 0) + 1
        seq = self._eh_seq
        self.eh_list_source = []
        self.eh_page_offset = 0
        self.is_loading_more_eh = False
        if getattr(self, 'rv_entity_history', None):
            self.rv_entity_history.loading_lock = False

        target_entity = dict(getattr(self, 'history_target_entity', {}) or {})
        eh_filter = getattr(self, 'current_eh_filter', 'ALL')
        is_seller = bool(self.is_seller_mode)
        cur_user = str(self.current_user_name or '').strip()
        is_supplier_mgmt = self.current_entity_type_mgmt == 'supplier'

        def _on_ok(req, result):
            if seq != getattr(self, '_eh_seq', 0):
                return
            threading.Thread(
                target=self._prepare_entity_history_worker,
                args=(result or [], target_entity, eh_filter, is_seller, cur_user, is_supplier_mgmt, seq),
                daemon=True,
            ).start()

        def _on_fail(req, err):
            if seq != getattr(self, '_eh_seq', 0):
                return
            if getattr(self, 'rv_entity_history', None):
                self._preserve_rv_scroll_on_append(
                    self.rv_entity_history,
                    [{
                        'type_str': 'Erreur', 'ref_str': '', 'entity_str': 'Erreur de connexion serveur.',
                        'date_str': '', 'amount_text': '', 'icon': 'wifi-off',
                        'icon_color': [0.8, 0, 0, 1], 'bg_color': [1, 1, 1, 1],
                        'is_local': False, 'raw_data': None,
                    }],
                    reset=True,
                )

        UrlRequest(
            f'{self.api_base}/api/history?start_date={start_date}&end_date={end_date}',
            on_success=_on_ok,
            on_failure=_on_fail,
            on_error=_on_fail,
        )

    def _prepare_entity_history_worker(self, result: list, target_entity: dict, eh_filter: str, is_seller: bool, cur_user: str, is_supplier_mgmt: bool, seq: int):
        target_id = str(target_entity.get('id', '')).strip()
        target_name = str(target_entity.get('name', '')).strip().lower()
        main_prefixes = (DOC_BV, DOC_BA, DOC_FC, DOC_FF, DOC_RC, DOC_RF, DOC_FP, DOC_DP, DOC_BI, DOC_TR, DOC_BE, DOC_BS)
        filtered_entries = []

        for item in result:
            if seq != getattr(self, '_eh_seq', 0):
                return
            if is_seller and str(item.get('user', '')).strip() != cur_user:
                continue
            item_eid = item.get('entity_id')
            if item_eid is not None and target_id:
                if str(item_eid).strip() != target_id:
                    continue
            elif str(item.get('entity', '')).strip().lower() != target_name:
                continue
            desc = str(item.get('desc', '')).strip()
            desc_low = desc.lower()
            prefix = desc[:2].upper() if len(desc) >= 2 else ''
            is_main_doc = prefix in main_prefixes
            is_excess = any(k in desc_low for k in ('excédent', 'excedent', 'فائض'))
            is_linked_doc_payment = (
                not is_main_doc
                and not is_excess
                and (
                    'دفعة من' in desc
                    or 'payment from' in desc_low
                    or bool(re.search(r'\b(?:BV|BA|FC|FF|RC|RF|FP|DP|BI|TR|BE|BS)[-\s#]*\d+', desc, re.IGNORECASE))
                )
            )
            if is_linked_doc_payment:
                continue

            if eh_filter != 'ALL':
                if eh_filter in ('PAY_CLIENT', 'PAY_SUPP'):
                    if is_main_doc:
                        continue
                elif prefix != eh_filter:
                    continue

            filtered_entries.append({
                '_server_raw': item,
                '_is_supplier_mgmt': is_supplier_mgmt,
            })

        if not filtered_entries:
            filtered_entries.append({
                '_preformatted': {
                    'type_str': 'Information', 'ref_str': '', 'entity_str': 'Aucune transaction trouvée.',
                    'date_str': '', 'amount_text': '', 'icon': 'filter-outline',
                    'icon_color': [0.5, 0.5, 0.5, 1], 'bg_color': [1, 1, 1, 1],
                    'is_local': False, 'raw_data': None,
                }
            })

        self._apply_entity_history_source(filtered_entries, seq)

    @mainthread
    def _apply_entity_history_source(self, source_entries: list, seq: int):
        if seq != getattr(self, '_eh_seq', 0):
            return
        if not getattr(self, 'entity_hist_dialog', None) or not self.entity_hist_dialog.parent:
            return
        self.eh_list_source = source_entries
        self.eh_page_offset = 0
        self.is_loading_more_eh = False
        if getattr(self, 'rv_entity_history', None):
            self.rv_entity_history.loading_lock = False
            self.rv_entity_history.refresh_from_data()
        self.load_more_entity_history(reset=True)

    def load_more_entity_history(self, reset: bool = False):
        if getattr(self, 'is_loading_more_eh', False) and not reset:
            return
        if reset:
            self.eh_page_offset = 0
            self.is_loading_more_eh = False
            if getattr(self, 'rv_entity_history', None):
                self.rv_entity_history.loading_lock = False
                self.rv_entity_history.scroll_y = 1.0
                self.rv_entity_history.data = []

        src = getattr(self, 'eh_list_source', [])
        total_items = len(src)
        if self.eh_page_offset >= total_items:
            self.is_loading_more_eh = False
            if getattr(self, 'rv_entity_history', None):
                self.rv_entity_history.loading_lock = False
            return

        self.is_loading_more_eh = True
        start = self.eh_page_offset
        batch_size = getattr(self, 'batch_size', 50)
        end = min(start + batch_size, total_items)
        batch = src[start:end]
        seq = getattr(self, '_eh_seq', 0)
        threading.Thread(
            target=self._process_entity_history_batch,
            args=(batch, reset, len(batch), seq),
            daemon=True,
        ).start()

    def _process_entity_history_batch(self, batch: list, reset: bool, batch_len: int, seq: int):
        main_prefixes = (DOC_BV, DOC_BA, DOC_FC, DOC_FF, DOC_RC, DOC_RF, DOC_FP, DOC_DP, DOC_BI, DOC_TR, DOC_BE, DOC_BS)
        rv_data = []
        for entry in batch:
            try:
                if '_preformatted' in entry:
                    rv_data.append(entry['_preformatted'])
                    continue
                item = entry['_server_raw']
                is_supplier_mgmt = entry.get('_is_supplier_mgmt', False)
                desc = str(item.get('desc', '')).strip()
                desc_low = desc.lower()
                prefix = desc[:2].upper() if len(desc) >= 2 else ''
                amount = FinancialEngine.to_decimal(item.get('amount', 0))
                is_main_doc = prefix in main_prefixes
                is_excess = any(k in desc_low for k in ('excédent', 'excedent', 'فائض'))

                vis = DOC_VISUALS.get(prefix, {'icon': 'file-document', 'color': (0.2, 0.2, 0.2, 1), 'bg': (0.98, 0.98, 0.99, 1)})
                icon, color, bg_c = vis['icon'], vis['color'], vis['bg']
                amount_text = FinancialEngine.format_money(abs(amount))
                final_desc = desc
                type_str = DOC_LABELS_FR.get(prefix, 'Opération')

                if not is_main_doc:
                    if amount < 0:
                        is_supp = is_supplier_mgmt or any(k in desc_low for k in ('règlement', 'reglement', 'supplier', 'سداد'))
                        icon = 'cash-refund' if is_supp else 'cash-plus'
                        color = (0.88, 0.45, 0, 1) if is_supp else (0.04, 0.62, 0.25, 1)
                        bg_c = (1, 0.95, 0.9, 1) if is_supp else (0.93, 1, 0.94, 1)
                        type_str = 'Règlement' if is_supp else 'Versement'
                        amount_text = f'+ {FinancialEngine.format_money(abs(amount))}'
                        final_desc = 'Versement (Excédent)' if is_excess else (desc if desc else f"{type_str} ({item.get('user', '')})")
                    else:
                        icon, color, bg_c = 'notebook-edit', (0.82, 0.12, 0.12, 1), (1, 0.94, 0.94, 1)
                        type_str = 'Crédit / Dette'
                        amount_text = f'- {FinancialEngine.format_money(abs(amount))}'
                        final_desc = desc if ('crédit' in desc_low or 'dette' in desc_low) else f'Crédit ({desc})'

                rv_data.append({
                    'type_str': type_str,
                    'ref_str': f"{item.get('time', '')} • {item.get('user', '')}",
                    'entity_str': final_desc,
                    'date_str': '',
                    'amount_text': amount_text,
                    'icon': icon,
                    'icon_color': color,
                    'bg_color': bg_c,
                    'is_local': False,
                    'raw_data': item,
                    'key': '',
                })
            except Exception:
                continue
        self._append_entity_history_to_rv(rv_data, reset, batch_len, seq)

    @mainthread
    def _append_entity_history_to_rv(self, new_data: list, reset: bool, consumed_len: int, seq: int):
        if seq != getattr(self, '_eh_seq', 0):
            return
        if not getattr(self, 'rv_entity_history', None) or not getattr(self, 'entity_hist_dialog', None) or not self.entity_hist_dialog.parent:
            self.is_loading_more_eh = False
            return
        if reset:
            self.eh_page_offset = consumed_len
        else:
            self.eh_page_offset += consumed_len
        self._preserve_rv_scroll_on_append(self.rv_entity_history, new_data, reset)
        self.is_loading_more_eh = False

    def save_to_history(self, data: dict, synced: bool = False):
        if not synced:
            self.notify('Sauvegarde locale...', 'warning')
        key_name = None
        if self.editing_transaction_key and self.editing_transaction_key != 'SERVER_EDIT_MODE':
            key_name = self.editing_transaction_key
            if self.offline_store.exists(key_name):
                old_data = self.offline_store.get(key_name).get('order_data', {})
                if old_data.get('is_simple_payment') and old_data.get('entity_id'):
                    self.update_local_entity_balance(old_data['entity_id'], float(old_data.get('amount', 0)))
        if not key_name:
            ts_sec = int(time.time())
            uid = random.randint(1000, 9999)
            suffix = 'PAY' if data.get('is_simple_payment') else data.get('doc_type', DOC_BV)
            key_name = f'{ts_sec}_{uid}_{suffix}'

        self.offline_store.put(key_name, order_data=data, synced=synced, sync_timestamp=time.time() if synced else 0)
        self.editing_transaction_key = None
        if not synced:
            self._reset_notification_state(0)
            if getattr(self, 'pending_dialog', None) and self.pending_dialog.parent:
                self.refresh_history_list()

    def show_pending_dialog(self, initial_start=None, initial_end=None, initial_filter: str = 'ALL', initial_period_key: str = 'auj'):
        self.current_history_filter = initial_filter or 'ALL'
        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, height=min(dp(605), Window.height * 0.82), padding=[0, dp(2), 0, 0])
        filter_card = MDCard(orientation='vertical', size_hint=(1, None), adaptive_height=True, radius=[12], elevation=0, md_bg_color=(0.96, 0.97, 0.99, 1), line_color=(0.88, 0.9, 0.94, 1), line_width=1, padding=dp(8), spacing=dp(8))

        tabs_container, self.hist_period_btns = self._ui_period_tabs(self.filter_history_list, self.open_history_date_picker)
        filter_card.add_widget(tabs_container)

        if not self.is_seller_mode:
            self.btn_hist_filter = MDCard(orientation='horizontal', size_hint=(1, None), height=dp(38), radius=[10], elevation=0, md_bg_color=(0.22, 0.24, 0.28, 1), ripple_behavior=True, padding=[dp(12), 0], spacing=dp(8), on_release=self.open_history_filter_menu)
            self.btn_hist_filter.add_widget(MDIcon(icon='filter-variant', theme_text_color='Custom', text_color=(1, 1, 1, 1), font_size='18sp', size_hint_x=None, width=dp(20), pos_hint={'center_y': 0.5}))
            self.lbl_hist_filter = MDLabel(text='FILTRER PAR TYPE', halign='center', valign='middle', bold=True, font_size='12.5sp', max_lines=1, shorten=True, theme_text_color='Custom', text_color=(1, 1, 1, 1))
            self.btn_hist_filter.add_widget(self.lbl_hist_filter)
            self.btn_hist_filter.add_widget(MDIcon(icon='chevron-down', theme_text_color='Custom', text_color=(1, 1, 1, 1), font_size='20sp', size_hint_x=None, width=dp(20), pos_hint={'center_y': 0.5}))
            if self.current_history_filter != 'ALL':
                filter_labels = {
                    'VERSEMENT': 'Versement',
                    'REGLEMENT': 'Règlement',
                    'CREDIT': 'Crédit / Dette',
                }
                disp_lbl = filter_labels.get(self.current_history_filter, self.current_history_filter)
                self.btn_hist_filter.md_bg_color = (0, 0.55, 0.8, 1)
                self.lbl_hist_filter.text = f'FILTRE : {disp_lbl}'
            filter_card.add_widget(self.btn_hist_filter)

        self.lbl_hist_period = MDLabel(text='', halign='center', font_style='Caption', bold=True, theme_text_color='Secondary', size_hint_y=None, height=dp(18))
        filter_card.add_widget(self.lbl_hist_period)
        content.add_widget(filter_card)

        self.rv_history = HistoryRecycleView()
        self.rv_history.size_hint_y = 1
        content.add_widget(self.rv_history)
        content.add_widget(self._ui_card_btn('FERMER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), height=46, on_release=lambda *a: self.pending_dialog.dismiss() if getattr(self, 'pending_dialog', None) else None))

        self.pending_dialog = MDDialog(
            title='Historique des Opérations',
            type='custom',
            content_cls=content,
            size_hint=(0.96, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.pending_dialog)
        self.pending_dialog.open()
        if initial_period_key == 'custom' and initial_start:
            self.filter_history_list('custom', initial_start, initial_end or initial_start)
        else:
            self.filter_history_list(initial_period_key or 'auj')

    def open_history_filter_menu(self, instance):
        filters = [
            ('Tout', 'ALL'), ('Vente (BV)', DOC_BV), ('Achat (BA)', DOC_BA),
            ('Versement', 'VERSEMENT'), ('Règlement', 'REGLEMENT'), ('Crédit / Dette', 'CREDIT'),
            ('Bon Initial (BI)', DOC_BI), ('Bon Commande (DP)', DOC_DP), ('Proforma (FP)', DOC_FP),
            ('Transfert (TR)', DOC_TR), ('Facture Vente (FC)', DOC_FC), ('Facture Achat (FF)', DOC_FF),
            ('Retour Client (RC)', DOC_RC), ('Retour Frns (RF)', DOC_RF), ('Bon Entrée (BE)', DOC_BE), ('Bon Sortie (BS)', DOC_BS),
        ]
        special_styles = {
            'ALL': ('filter-check', (0.1, 0.45, 0.85, 1)),
            'VERSEMENT': ('cash-plus', (0.04, 0.62, 0.25, 1)),
            'REGLEMENT': ('cash-refund', (0.88, 0.45, 0, 1)),
            'CREDIT': ('notebook-edit', (0.82, 0.12, 0.12, 1)),
        }
        cur_code = getattr(self, 'current_history_filter', 'ALL')
        options = [
            {
                'label': label,
                'code': code,
                'icon': special_styles[code][0] if code in special_styles else DOC_VISUALS.get(code, {}).get('icon', 'file'),
                'color': special_styles[code][1] if code in special_styles else DOC_VISUALS.get(code, {}).get('color', (0.4, 0.45, 0.5, 1)),
            }
            for label, code in filters
        ]
        self.hist_filter_dialog = self._ui_filter_menu('Filtrer par type', options, cur_code, self.set_history_filter)

    def set_history_filter(self, filter_type: str):
        self.current_history_filter = filter_type
        filter_labels = {
            'VERSEMENT': 'Versement',
            'REGLEMENT': 'Règlement',
            'CREDIT': 'Crédit / Dette',
        }
        disp_lbl = filter_labels.get(filter_type, filter_type)
        if getattr(self, 'btn_hist_filter', None) and getattr(self, 'lbl_hist_filter', None):
            if filter_type == 'ALL':
                self.btn_hist_filter.md_bg_color = (0.22, 0.24, 0.28, 1)
                self.lbl_hist_filter.text = 'FILTRER PAR TYPE'
            else:
                self.btn_hist_filter.md_bg_color = (0, 0.55, 0.8, 1)
                self.lbl_hist_filter.text = f'FILTRE : {disp_lbl}'
        self.notify(f'Filtre actif : {disp_lbl}', 'info')
        self.refresh_history_list()

    def open_history_date_picker(self, instance):
        dp_dlg = MDDatePicker(mode='range')
        dp_dlg.bind(on_save=lambda inst, val, dr: self.filter_history_list('custom', dr[0], dr[-1]) if dr else self.filter_history_list('custom', val, val))
        dp_dlg.open()

    def refresh_history_list(self):
        today = datetime.now().date()
        start_d = getattr(self, 'history_view_start', today)
        end_d = getattr(self, 'history_view_end', today)
        Clock.schedule_once(lambda dt: self._process_history_data(start_d, end_d), 0.05)

    def filter_history_list(self, filter_type=None, specific_date=None, specific_end_date=None):
        if not getattr(self, 'hist_period_btns', None):
            if specific_date:
                self.history_view_start = specific_date
                self.history_view_end = specific_end_date or specific_date
            return

        today = datetime.now().date()
        start_d, end_d = today, today
        cal_lbl = 'CAL'
        active_k = filter_type or 'auj'

        if filter_type == 'custom' and specific_date:
            start_d, end_d = specific_date, (specific_end_date or specific_date)
            cal_lbl = start_d.strftime('%d/%m') if start_d == end_d else 'CAL'
        elif filter_type == 'hier':
            start_d = end_d = today - timedelta(days=1)
        elif filter_type == 'semaine':
            start_d = today - timedelta(days=(today.weekday() + 2) % 7)
        elif filter_type == 'mois':
            start_d = today.replace(day=1)
        else:
            active_k = 'auj'

        self._hist_period_key = active_k
        self._activate_period_tab(self.hist_period_btns, active_k, cal_lbl)
        self.history_view_start = start_d
        self.history_view_end = end_d
        if getattr(self, 'lbl_hist_period', None):
            self.lbl_hist_period.text = f"Date : {start_d.strftime('%d/%m/%Y')}" if start_d == end_d else f"Du {start_d.strftime('%d/%m/%Y')} au {end_d.strftime('%d/%m/%Y')}"
        self.refresh_history_list()

    def _process_history_data(self, start_date, end_date):
        self._history_seq = getattr(self, '_history_seq', 0) + 1
        seq = self._history_seq
        self.history_list_source = []
        self.history_page_offset = 0
        self.is_loading_more_history = False
        if getattr(self, 'rv_history', None):
            self.rv_history.loading_lock = False

        local_rows = []
        local_items = []
        for k in list(self.offline_store.keys()):
            try:
                item_store = self.offline_store.get(k)
                if item_store.get('synced', False):
                    continue
                data = item_store.get('order_data', {})
                if self.is_seller_mode and str(data.get('user_name', '')).strip() != self.current_user_name:
                    continue
                doc_type = data.get('doc_type', DOC_BV)
                is_simple = data.get('is_simple_payment', False)
                is_expense = data.get('is_expense', False)
                if is_simple:
                    amt_loc = FinancialEngine.to_decimal(data.get('amount', 0))
                    if amt_loc >= 0:
                        is_supp = data.get('type', 'client_pay') == 'supplier_pay' or 'règlement' in str(data.get('custom_label', '')).lower()
                        local_filter_code = 'REGLEMENT' if is_supp else 'VERSEMENT'
                    else:
                        local_filter_code = 'CREDIT'
                elif is_expense:
                    local_filter_code = 'EXPENSE'
                else:
                    local_filter_code = doc_type
                if self.current_history_filter != 'ALL' and local_filter_code != self.current_history_filter:
                    continue
                parts = k.split('_')
                if parts[0].isdigit():
                    ts_val = int(parts[0])
                    item_date = datetime.fromtimestamp(ts_val).date()
                    if start_date <= item_date <= end_date:
                        local_items.append((ts_val, k, item_store))
            except Exception:
                continue

        local_items.sort(key=lambda x: x[0], reverse=True)
        for ts_val, k, item_store in local_items:
            data = item_store['order_data']
            doc_type = data.get('doc_type', DOC_BV)
            is_simple = data.get('is_simple_payment', False)
            is_expense = data.get('is_expense', False)
            sync_err = item_store.get('sync_error', '')
            dt_str = datetime.fromtimestamp(ts_val).strftime('%H:%M')

            ent_id = data.get('entity_id')
            entity_name = 'COMPTOIR'
            if doc_type == DOC_TR:
                loc = data.get('purchase_location', LOC_STORE)
                entity_name = 'Magasin -> Dépôt' if loc == LOC_STORE else 'Dépôt -> Magasin'
            elif is_expense:
                entity_name = data.get('category', 'Dépense')
            elif ent_id:
                found = next((c for c in self.all_clients if c['id'] == ent_id), None) or next((s for s in self.all_suppliers if s['id'] == ent_id), None)
                entity_name = found.get('name', 'Tiers') if found else 'Tiers'

            if is_simple or is_expense:
                amount = FinancialEngine.to_decimal(data.get('amount', 0))
            else:
                ht, tva = FinancialEngine.calculate_cart_totals(data.get('items', []), doc_type in (DOC_FC, DOC_FF))
                timbre = FinancialEngine.to_decimal(data.get('payment_info', {}).get('timbre', 0)) if doc_type in (DOC_FC, DOC_FF) else Decimal('0')
                amount = ht + tva + timbre

            full_doc_name = 'Dépense (Local)' if is_expense else DOC_LABELS_FR.get(doc_type, doc_type)
            vis = DOC_VISUALS.get(doc_type, {'icon': 'file-document', 'color': (0, 0.5, 0.8, 1), 'bg': (1, 1, 1, 1)})
            icon_name, icon_color, bg_col = vis['icon'], vis['color'], vis['bg']
            amount_text = FinancialEngine.format_money(abs(amount))

            if sync_err:
                bg_col = (1, 0.88, 0.88, 1)
                icon_name = 'alert-circle'
                icon_color = (0.85, 0, 0, 1)
            elif is_expense:
                icon_name, icon_color, bg_col = 'cash-minus', (0.8, 0.1, 0.1, 1), (1, 0.94, 0.94, 1)
            elif doc_type in (DOC_TR, DOC_BE, DOC_BS):
                amount_text = 'Stock'
            elif doc_type == DOC_DP:
                amount_text = 'Commande'
            elif doc_type == DOC_DS:
                amount_text = 'Demande'
            elif is_simple:
                p_type = data.get('type', 'client_pay')
                if amount >= 0:
                    is_supp = p_type == 'supplier_pay' or 'règlement' in str(data.get('custom_label', '')).lower()
                    full_doc_name = 'Règlement' if is_supp else 'Versement'
                    icon_name = 'cash-refund' if is_supp else 'cash-plus'
                    icon_color = (0.88, 0.45, 0, 1) if is_supp else (0.04, 0.62, 0.25, 1)
                    bg_col = (1, 0.95, 0.9, 1) if is_supp else (0.93, 1, 0.94, 1)
                    amount_text = f'+ {FinancialEngine.format_money(abs(amount))}'
                else:
                    full_doc_name, icon_name, icon_color, bg_col = 'Crédit / Dette', 'notebook-edit', (0.82, 0.12, 0.12, 1), (1, 0.94, 0.94, 1)
                    amount_text = f'- {FinancialEngine.format_money(abs(amount))}'

            ref_prefix = 'Erreur Sync' if sync_err else 'Local'
            local_rows.append({
                'type_str': full_doc_name,
                'ref_str': f'{ref_prefix} • {self.current_user_name}',
                'entity_str': sync_err if sync_err else entity_name,
                'date_str': dt_str,
                'amount_text': amount_text,
                'icon': icon_name,
                'icon_color': icon_color,
                'bg_color': bg_col,
                'is_local': True,
                'key': k,
                'raw_data': None,
            })

        self._history_local_rows = list(local_rows)

        if self.is_server_reachable:
            if local_rows:
                self.history_list_source = [{'_preformatted': r} for r in local_rows]
                self.load_more_history(reset=True)
            elif getattr(self, 'rv_history', None):
                self._preserve_rv_scroll_on_append(
                    self.rv_history,
                    [{
                        'type_str': 'Chargement...', 'ref_str': '', 'entity_str': 'Veuillez patienter',
                        'date_str': '', 'amount_text': '', 'icon': 'timer-sand',
                        'icon_color': [0.5, 0.5, 0.5, 1], 'bg_color': [1, 1, 1, 1],
                        'is_local': False, 'key': '', 'raw_data': None,
                    }],
                    reset=True,
                )
            UrlRequest(
                f'{self.api_base}/api/history?start_date={start_date}&end_date={end_date}',
                on_success=lambda r, res, s=seq: self._on_history_server_loaded(r, res, seq=s),
                on_failure=lambda r, e, s=seq: self._on_history_fail(r, e, seq=s),
                on_error=lambda r, e, s=seq: self._on_history_fail(r, e, seq=s),
            )
        else:
            entries = [{'_preformatted': r} for r in local_rows]
            if not entries:
                entries.append({
                    '_preformatted': {
                        'type_str': 'Information', 'ref_str': '', 'entity_str': 'Aucune opération trouvée.',
                        'date_str': '', 'amount_text': '', 'icon': 'information-outline',
                        'icon_color': [0.5, 0.5, 0.5, 1], 'bg_color': [1, 1, 1, 1],
                        'is_local': False, 'key': '', 'raw_data': None,
                    }
                })
            self.history_list_source = entries
            self.load_more_history(reset=True)

    def _on_history_server_loaded(self, req, result, seq=None):
        if seq is not None and seq != getattr(self, '_history_seq', 0):
            return
        cur_seq = seq if seq is not None else getattr(self, '_history_seq', 0)
        local_copy = list(getattr(self, '_history_local_rows', []))
        hist_filter = self.current_history_filter
        is_seller = bool(self.is_seller_mode)
        cur_user = str(self.current_user_name or '').strip()
        threading.Thread(
            target=self._prepare_history_server_worker,
            args=(result or [], local_copy, hist_filter, is_seller, cur_user, cur_seq),
            daemon=True,
        ).start()

    def _prepare_history_server_worker(self, result: list, local_rows: list, hist_filter: str, is_seller: bool, cur_user: str, seq: int):
        main_prefixes = (DOC_BV, DOC_BA, DOC_RC, DOC_RF, DOC_TR, DOC_FP, DOC_DP, DOC_BI, DOC_FC, DOC_FF, DOC_BE, DOC_BS)
        entries = [{'_preformatted': r} for r in local_rows]

        for item in result:
            if seq != getattr(self, '_history_seq', 0):
                return
            if is_seller and str(item.get('user', '')).strip() != cur_user:
                continue
            desc = str(item.get('desc', '')).strip()
            desc_low = desc.lower()
            prefix = desc[:2].upper() if len(desc) >= 2 else ''
            is_transfer = item.get('is_transfer', False)
            amount = FinancialEngine.to_decimal(item.get('amount', 0))

            is_main_doc = prefix in main_prefixes or is_transfer
            is_excess = any(k in desc_low for k in ('excédent', 'excedent', 'فائض'))
            if not is_main_doc and not is_excess and (
                'دفعة من' in desc
                or 'payment from' in desc_low
                or bool(re.search(r'\b(?:BV|BA|FC|FF|RC|RF|FP|DP|BI|TR|BE|BS)[-\s#]*\d+', desc, re.IGNORECASE))
            ):
                continue

            is_reg = any(k in desc_low for k in ('règlement', 'reglement', 'سداد', 'supplier'))
            if hist_filter != 'ALL':
                if hist_filter == DOC_TR:
                    if not is_transfer and prefix != DOC_TR:
                        continue
                elif hist_filter == 'VERSEMENT':
                    if is_main_doc or amount >= 0 or is_reg:
                        continue
                elif hist_filter == 'REGLEMENT':
                    if is_main_doc or amount >= 0 or not is_reg:
                        continue
                elif hist_filter == 'CREDIT':
                    if is_main_doc or amount < 0:
                        continue
                else:
                    if is_transfer or not is_main_doc or prefix != hist_filter:
                        continue

            entries.append({'_server_raw': item})

        if not entries:
            entries.append({
                '_preformatted': {
                    'type_str': 'Information', 'ref_str': '', 'entity_str': 'Aucune opération trouvée.',
                    'date_str': '', 'amount_text': '', 'icon': 'information-outline',
                    'icon_color': [0.5, 0.5, 0.5, 1], 'bg_color': [1, 1, 1, 1],
                    'is_local': False, 'key': '', 'raw_data': None,
                }
            })

        self._apply_history_source(entries, seq)

    @mainthread
    def _apply_history_source(self, source_entries: list, seq: int):
        if seq != getattr(self, '_history_seq', 0):
            return
        if not getattr(self, 'pending_dialog', None) or not self.pending_dialog.parent:
            return
        self.history_list_source = source_entries
        self.history_page_offset = 0
        self.is_loading_more_history = False
        if getattr(self, 'rv_history', None):
            self.rv_history.loading_lock = False
            self.rv_history.refresh_from_data()
        self.load_more_history(reset=True)

    def load_more_history(self, reset: bool = False):
        if getattr(self, 'is_loading_more_history', False) and not reset:
            return
        if reset:
            self.history_page_offset = 0
            self.is_loading_more_history = False
            if getattr(self, 'rv_history', None):
                self.rv_history.loading_lock = False
                self.rv_history.scroll_y = 1.0
                self.rv_history.data = []

        src = getattr(self, 'history_list_source', [])
        total_items = len(src)
        if self.history_page_offset >= total_items:
            self.is_loading_more_history = False
            if getattr(self, 'rv_history', None):
                self.rv_history.loading_lock = False
            return

        self.is_loading_more_history = True
        start = self.history_page_offset
        batch_size = getattr(self, 'batch_size', 50)
        end = min(start + batch_size, total_items)
        batch = src[start:end]
        seq = getattr(self, '_history_seq', 0)
        threading.Thread(
            target=self._process_history_batch,
            args=(batch, reset, len(batch), seq),
            daemon=True,
        ).start()

    def _process_history_batch(self, batch: list, reset: bool, batch_len: int, seq: int):
        main_prefixes = (DOC_BV, DOC_BA, DOC_RC, DOC_RF, DOC_TR, DOC_FP, DOC_DP, DOC_BI, DOC_FC, DOC_FF, DOC_BE, DOC_BS)
        rv_data = []
        for entry in batch:
            try:
                if '_preformatted' in entry:
                    rv_data.append(entry['_preformatted'])
                    continue
                item = entry['_server_raw']
                desc = str(item.get('desc', '')).strip()
                desc_low = desc.lower()
                prefix = desc[:2].upper() if len(desc) >= 2 else ''
                is_transfer = item.get('is_transfer', False)
                amount = FinancialEngine.to_decimal(item.get('amount', 0))
                is_main_doc = prefix in main_prefixes or is_transfer
                is_reg = any(k in desc_low for k in ('règlement', 'reglement', 'سداد', 'supplier'))

                raw_ent = str(item.get('entity', ''))
                ent_disp = raw_ent.replace('➔', ' -> ').replace('\uf0e0', ' -> ').replace('\uf0da', ' -> ')
                if is_transfer:
                    low_ent = raw_ent.lower()
                    if 'dép' in low_ent and 'mag' in low_ent:
                        ent_disp = 'Dépôt -> Magasin' if low_ent.find('dép') < low_ent.find('mag') else 'Magasin -> Dépôt'
                elif ServerProtocol.is_default_entity_name(raw_ent):
                    ent_disp = 'COMPTOIR'

                full_doc_name = DOC_LABELS_FR.get(prefix, desc)
                vis = DOC_VISUALS.get(DOC_TR if is_transfer else prefix, {'icon': 'file-document', 'color': (0, 0.5, 0.8, 1), 'bg': (0.98, 0.99, 1, 1)})
                bg_col, icon_name, icon_color = vis['bg'], vis['icon'], vis['color']
                amount_text = FinancialEngine.format_money(abs(amount))

                if is_transfer:
                    full_doc_name, amount_text = 'Transfert Stock', 'Stock'
                elif not is_main_doc:
                    if amount < 0:
                        full_doc_name = 'Règlement' if is_reg else 'Versement'
                        icon_name = 'cash-refund' if is_reg else 'cash-plus'
                        icon_color = (0.88, 0.45, 0, 1) if is_reg else (0.04, 0.62, 0.25, 1)
                        bg_col = (1, 0.95, 0.9, 1) if is_reg else (0.93, 1, 0.94, 1)
                        amount_text = f'+ {FinancialEngine.format_money(abs(amount))}'
                    else:
                        full_doc_name, icon_name, icon_color, bg_col = 'Crédit / Dette', 'notebook-edit', (0.82, 0.12, 0.12, 1), (1, 0.94, 0.94, 1)
                        amount_text = f'- {FinancialEngine.format_money(abs(amount))}'
                elif prefix in (DOC_BE, DOC_BS):
                    amount_text = 'Stock'
                elif prefix == DOC_DP:
                    amount_text = 'Commande'

                t_raw = str(item.get('time', ''))
                time_str = t_raw.split(' ')[1] if ' ' in t_raw else t_raw
                rv_data.append({
                    'type_str': full_doc_name,
                    'ref_str': f"{desc} • {item.get('user', '')}",
                    'entity_str': ent_disp,
                    'date_str': time_str,
                    'amount_text': amount_text,
                    'icon': icon_name,
                    'icon_color': icon_color,
                    'bg_color': bg_col,
                    'is_local': False,
                    'key': '',
                    'raw_data': item,
                })
            except Exception:
                continue
        self._append_history_to_rv(rv_data, reset, batch_len, seq)

    @mainthread
    def _append_history_to_rv(self, new_data: list, reset: bool, consumed_len: int, seq: int):
        if seq != getattr(self, '_history_seq', 0):
            return
        if not getattr(self, 'rv_history', None) or not getattr(self, 'pending_dialog', None) or not self.pending_dialog.parent:
            self.is_loading_more_history = False
            return
        if reset:
            self.history_page_offset = consumed_len
        else:
            self.history_page_offset += consumed_len
        self._preserve_rv_scroll_on_append(self.rv_history, new_data, reset)
        self.is_loading_more_history = False

    def _on_history_fail(self, req, err, seq=None):
        if seq is not None and seq != getattr(self, '_history_seq', 0):
            return
        entries = [{'_preformatted': r} for r in getattr(self, '_history_local_rows', [])]
        entries.append({
            '_preformatted': {
                'type_str': 'Erreur', 'ref_str': str(err), 'entity_str': 'Erreur de chargement serveur.',
                'date_str': '', 'amount_text': '', 'icon': 'alert-circle',
                'icon_color': [0.8, 0, 0, 1], 'bg_color': [1, 1, 1, 1],
                'is_local': False, 'key': '', 'raw_data': None,
            }
        })
        self.history_list_source = entries
        self.history_page_offset = 0
        self.is_loading_more_history = False
        self.load_more_history(reset=True)

    def handle_pending_item(self, key: str):
        if not self.offline_store.exists(key):
            return
        item_data = self.offline_store.get(key)
        data = item_data.get('order_data', {})
        doc_type = data.get('doc_type', DOC_BV)
        sync_err = item_data.get('sync_error', '')

        def _delete_local():
            if self.srv_dialog:
                self.srv_dialog.dismiss()
            self.offline_store.delete(key)
            self._reset_notification_state(0)
            self.notify('Opération locale supprimée.', 'info')
            if getattr(self, 'pending_dialog', None) and self.pending_dialog.parent:
                self.refresh_history_list()

        def _confirm_del(x):
            self.confirm_del_dialog = self._ui_confirm_dialog(
                title='Confirmation',
                message='Voulez-vous vraiment supprimer cette opération locale ?',
                confirm_text='OUI, SUPPRIMER',
                cancel_text='NON',
                icon='trash-can-outline',
                confirm_icon='trash-can-outline',
                on_confirm=_delete_local,
            )

        def _retry_sync(x):
            if self.srv_dialog:
                self.srv_dialog.dismiss()
            item_data.pop('sync_error', None)
            self.offline_store.put(key, **item_data)
            self.try_sync_offline_data()
            self.notify('Nouvelle tentative de synchronisation...', 'info')

        vis = DOC_VISUALS.get(doc_type, {'icon': 'file-document', 'color': (0.2, 0.3, 0.5, 1), 'bg': (0.96, 0.97, 0.99, 1)})
        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, height=min(dp(580), Window.height * 0.84), padding=[0, 0, 0, 0])

        top_bar = MDBoxLayout(orientation='horizontal', size_hint=(1, None), height=dp(38), spacing=dp(8))
        top_bar.add_widget(MDLabel(text='Détails (Non synchronisé)', font_style='H6', bold=True, theme_text_color='Primary', valign='center'))
        top_bar.add_widget(self._ui_icon_pill('trash-can-outline', (1, 0.93, 0.93, 1), (0.82, 0.12, 0.12, 1), on_release=_confirm_del, border_color=(0.94, 0.74, 0.74, 1), size_dp=36, icon_size='19sp'))
        top_bar.add_widget(self._ui_icon_pill('close', (0.92, 0.93, 0.95, 1), (0.35, 0.35, 0.4, 1), on_release=lambda x: self.srv_dialog.dismiss(), size_dp=36, icon_size='19sp'))
        content.add_widget(top_bar)

        header_box = MDCard(orientation='vertical', adaptive_height=True, padding=dp(12), spacing=dp(6), md_bg_color=vis['bg'], line_color=(vis['color'][0], vis['color'][1], vis['color'][2], 0.25), line_width=1, radius=[14], elevation=0)
        header_box.add_widget(MDLabel(text=self.fix_text(DOC_LABELS_FR.get(doc_type, doc_type)), bold=True, font_style='Subtitle1', theme_text_color='Primary', adaptive_height=True))
        if sync_err:
            header_box.add_widget(self._ui_wrap_label(f'Erreur serveur : {sync_err}', font_style='Caption', bold=True, theme_color='Custom', text_color=(0.82, 0.12, 0.12, 1), min_h=18))
        content.add_widget(header_box)

        scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
        lst = MDList(padding=[0, dp(2)], spacing=dp(4))
        for item in data.get('items', []):
            qty = FinancialEngine.to_decimal(item.get('qty', 0))
            price = FinancialEngine.to_decimal(item.get('price', 0))
            ib = MDBoxLayout(orientation='vertical', adaptive_height=True, padding=[dp(10), dp(8)], spacing=dp(3))
            lbl_prod = self._ui_wrap_label(self.fix_text(item.get('name', '')), font_style='Subtitle1', bold=True, theme_color='Primary', min_h=22)
            lbl_prod.max_lines = 2
            ib.add_widget(lbl_prod)
            ib.add_widget(MDLabel(text=f'{FinancialEngine.format_qty(qty)} x {FinancialEngine.format_money(price)}', theme_text_color='Secondary', font_style='Body2', bold=True, adaptive_height=True))
            lst.add_widget(ib)
            lst.add_widget(MDSeparator(height=dp(1), color=(0.91, 0.92, 0.94, 1)))
        if not data.get('items'):
            ib = MDBoxLayout(orientation='vertical', adaptive_height=True, padding=[dp(10), dp(8)])
            ib.add_widget(MDLabel(text=f"Montant : {FinancialEngine.format_money(data.get('amount', 0))}", font_style='Subtitle1', bold=True, theme_text_color='Primary', adaptive_height=True))
            lst.add_widget(ib)
        scroll.add_widget(lst)
        content.add_widget(scroll)

        actions = MDBoxLayout(orientation='vertical', spacing=dp(8), size_hint=(1, None), adaptive_height=True, padding=[0, dp(4), 0, 0])
        if sync_err:
            actions.add_widget(self._ui_card_btn('RÉESSAYER SYNC', (0.09, 0.44, 0.84, 1), icon='cloud-sync', height=46, radius=12, elevation=1, on_release=_retry_sync))
        elif doc_type not in (DOC_FC, DOC_FP, DOC_FF, DOC_DP, DOC_BI, DOC_BE, DOC_BS, DOC_DS) and not data.get('is_expense'):
            btn_imp_loc = self._ui_card_btn('IMPRIMER 80mm', (0.08, 0.45, 0.82, 1), icon='printer', height=46, radius=12, elevation=1)
            self._bind_bt_print_button(btn_imp_loc, data, len(data.get('items') or []), default_label='IMPRIMER 80mm')
            actions.add_widget(btn_imp_loc)
        actions.add_widget(self._ui_card_btn('FERMER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), height=46, on_release=lambda x: self.srv_dialog.dismiss()))
        content.add_widget(actions)

        self.srv_dialog = MDDialog(
            title='',
            type='custom',
            content_cls=content,
            size_hint=(0.96, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.srv_dialog, top_pad=14, side_pad=14, bottom_pad=12, spacer_top=0)
        self.srv_dialog.open()

    def handle_server_history_item(self, item_data: dict):
        self.notify('Chargement des détails...', 'info')
        is_tr_str = 'true' if item_data.get('is_transfer') else 'false'
        url = f"{self.api_base}/api/get_transaction_details?id={item_data['id']}&is_transfer={is_tr_str}"

        def _on_ok(req, res):
            if not isinstance(res, dict) or res.get('status') == 'error':
                self.notify('Erreur chargement détails', 'error')
                return
            for k in ('purchase_location', 'location', 'source_location', 'payment_method', 'paid_amount'):
                if k in res and res.get(k) is not None:
                    item_data[k] = res[k]
            self.show_server_transaction_details(item_data, res)

        UrlRequest(url, on_success=_on_ok, on_failure=lambda r, e: self.notify('Erreur chargement détails', 'error'), on_error=lambda r, e: self.notify('Erreur connexion', 'error'))

    def show_server_transaction_details(self, header_data: dict, result: dict):
        from kivy.uix.recycleboxlayout import RecycleBoxLayout

        if getattr(self, 'srv_dialog', None):
            try:
                self.srv_dialog.dismiss()
            except Exception:
                pass
            self.srv_dialog = None

        items = result.get('items', [])
        real_paid = result.get('paid_amount')
        if real_paid is None:
            real_paid = header_data.get('paid_amount', 0)
        paid_val = FinancialEngine.to_decimal(real_paid)
        header_data['paid_amount'] = float(paid_val)
        if result.get('payment_method') is not None:
            header_data['payment_method'] = result.get('payment_method', '')

        is_transfer = header_data.get('is_transfer', False)
        raw_ent = str(header_data.get('entity', ''))
        entity_name = raw_ent.replace('➔', ' -> ').replace('\uf0e0', ' -> ').replace('\uf0da', ' -> ')
        if is_transfer:
            low_raw = raw_ent.lower()
            if 'dép' in low_raw and 'mag' in low_raw:
                entity_name = 'Dépôt -> Magasin' if low_raw.find('dép') < low_raw.find('mag') else 'Magasin -> Dépôt'
        is_comptoir = ServerProtocol.is_default_entity_name(entity_name)

        prefix = str(header_data.get('desc', ''))[:2].upper()
        full_desc = str(header_data.get('desc', '')).lower()
        amount = FinancialEngine.to_decimal(header_data.get('amount', 0))

        display_total = FinancialEngine.to_decimal(result.get('final_total', 0))
        if display_total == 0 and items:
            for item in items:
                p = FinancialEngine.to_decimal(item.get('price', 0))
                q = FinancialEngine.to_decimal(item.get('qty', 0))
                t = FinancialEngine.to_decimal(item.get('tva', 0))
                l_ht = FinancialEngine.quantize_money(p * q)
                display_total += l_ht + FinancialEngine.quantize_money(l_ht * (t / Decimal('100')))
        timbre_to_show = FinancialEngine.to_decimal(result.get('stamp_duty', 0))

        main_docs = (DOC_BV, DOC_BA, DOC_RC, DOC_RF, DOC_TR, DOC_FP, DOC_FC, DOC_FF, DOC_DP, DOC_BI, DOC_BE, DOC_BS)
        is_financial_op = prefix not in main_docs and not is_transfer
        if is_financial_op:
            if amount < 0:
                is_reg = any(k in full_desc for k in ('règlement', 'reglement', 'سداد'))
                type_str = 'Règlement' if is_reg else 'Versement'
                doc_icon = 'cash-refund' if is_reg else 'cash-plus'
                amount_color = (0.88, 0.45, 0, 1) if is_reg else (0.04, 0.62, 0.25, 1)
                doc_bg = (1, 0.95, 0.9, 1) if is_reg else (0.93, 1, 0.94, 1)
                display_amt_str = f'+ {FinancialEngine.format_money(abs(amount))}'
            else:
                type_str = 'Crédit / Dette'
                doc_icon = 'notebook-edit'
                amount_color = (0.82, 0.12, 0.12, 1)
                doc_bg = (1, 0.94, 0.94, 1)
                display_amt_str = f'- {FinancialEngine.format_money(abs(amount))}'
        else:
            type_str = DOC_LABELS_FR.get(prefix, 'Opération')
            vis = DOC_VISUALS.get(DOC_TR if is_transfer else prefix, {'icon': 'file-document', 'color': (0.2, 0.3, 0.5, 1), 'bg': (0.96, 0.97, 0.99, 1)})
            doc_icon, amount_color, doc_bg = vis['icon'], vis['color'], vis['bg']
            display_amt_str = 'Commande / Quantité' if prefix in (DOC_BE, DOC_BS, DOC_DP) else FinancialEngine.format_money(display_total)

        is_today = str(header_data.get('time', '')).split(' ')[0] == str(datetime.now().date())
        can_edit = (not self.is_seller_mode) or is_today
        is_online_mode = self.is_server_reachable and not self.is_offline_mode
        is_from_split = header_data.get('_from_split_history', False)

        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, height=min(dp(610), Window.height * 0.85), padding=[0, 0, 0, 0])

        top_bar = MDBoxLayout(orientation='horizontal', size_hint=(1, None), height=dp(38), spacing=dp(8))
        top_bar.add_widget(MDLabel(text='Détails', font_style='H6', bold=True, theme_text_color='Primary', valign='center'))
        if can_edit and not is_from_split:
            top_bar.add_widget(
                self._ui_icon_pill(
                    'trash-can-outline',
                    (1, 0.93, 0.93, 1),
                    (0.82, 0.12, 0.12, 1),
                    on_release=lambda x: self.confirm_delete_server_transaction(header_data),
                    border_color=(0.94, 0.74, 0.74, 1),
                    size_dp=36,
                    icon_size='19sp',
                )
            )
        content.add_widget(top_bar)

        header_box = MDCard(orientation='vertical', size_hint=(1, None), adaptive_height=True, padding=dp(12), spacing=dp(6), md_bg_color=doc_bg, line_color=(amount_color[0], amount_color[1], amount_color[2], 0.25), line_width=1, radius=[14], elevation=0)
        top_info = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(42), spacing=dp(10))
        top_info.add_widget(self._ui_icon_pill(doc_icon, (1, 1, 1, 0.9), amount_color, size_dp=40, radius=20, icon_size='22sp'))
        title_col = MDBoxLayout(orientation='vertical', pos_hint={'center_y': 0.5}, spacing=dp(2))
        title_col.add_widget(MDLabel(text=self.fix_text(type_str), bold=True, font_style='Subtitle1', theme_text_color='Primary', adaptive_height=True))
        ref_txt = header_data.get('desc', '')
        date_str = str(header_data.get('time', ''))[:16]
        title_col.add_widget(MDLabel(text=self.fix_text(f'{ref_txt}  •  {date_str}' if ref_txt else date_str), font_style='Caption', theme_text_color='Secondary', adaptive_height=True))
        top_info.add_widget(title_col)
        header_box.add_widget(top_info)
        header_box.add_widget(MDSeparator(height=dp(1), color=(0, 0, 0, 0.08)))
        header_box.add_widget(self._ui_wrap_label(self.fix_text(entity_name), font_style='Subtitle2', bold=True, theme_color='Primary', min_h=20))

        if not is_transfer:
            if timbre_to_show > 0:
                header_box.add_widget(MDLabel(text=f'Droit de timbre : {FinancialEngine.format_money(timbre_to_show)}', theme_text_color='Custom', text_color=(0.5, 0, 0.5, 1), bold=True, font_style='Caption', adaptive_height=True))
            header_box.add_widget(MDLabel(text=f'Montant : {display_amt_str}', theme_text_color='Custom', text_color=amount_color, bold=True, font_style='H5', adaptive_height=True))
            if not is_financial_op and prefix not in (DOC_FP, DOC_DP, DOC_RC, DOC_RF, DOC_BE, DOC_BS):
                paid_dec = display_total if is_comptoir else paid_val
                diff = FinancialEngine.quantize_money(display_total - paid_dec)
                if abs(diff) < Decimal('0.05'):
                    header_box.add_widget(MDLabel(text='Statut : Payée', theme_text_color='Custom', text_color=(0, 0.62, 0.2, 1), bold=True, font_style='Subtitle2', adaptive_height=True))
                else:
                    pay_row = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(22), spacing=dp(8))
                    pay_row.add_widget(MDLabel(text=f'Versé : {FinancialEngine.format_money(paid_dec)}', theme_text_color='Custom', text_color=(0, 0.6, 0.2, 1), bold=True, font_style='Caption'))
                    if diff > Decimal('0.05'):
                        pay_row.add_widget(MDLabel(text=f'Crédit : {FinancialEngine.format_money(diff)}', theme_text_color='Custom', text_color=(0.85, 0, 0, 1), bold=True, font_style='Caption', halign='right'))
                    header_box.add_widget(pay_row)
        else:
            header_box.add_widget(MDLabel(text='Transfert de stock', font_style='Caption', theme_text_color='Hint', adaptive_height=True))
        content.add_widget(header_box)

        if is_from_split and header_data.get('_counterpart_error'):
            warn_card = MDCard(
                orientation='horizontal',
                size_hint=(1, None),
                height=dp(32),
                radius=[10],
                elevation=0,
                md_bg_color=(1, 0.95, 0.86, 1),
                line_color=(0.90, 0.62, 0.14, 0.55),
                line_width=1,
                padding=[dp(10), 0],
                spacing=dp(6),
            )
            warn_card.add_widget(MDIcon(icon='alert-circle-outline', theme_text_color='Custom', text_color=(0.85, 0.45, 0, 1), font_size='17sp', size_hint=(None, None), size=(dp(18), dp(18)), pos_hint={'center_y': 0.5}))
            warn_card.add_widget(MDLabel(text="Impossible de comparer (autre bon inaccessible)", font_style='Caption', bold=True, theme_text_color='Custom', text_color=(0.75, 0.38, 0, 1), valign='middle'))
            content.add_widget(warn_card)

        counterpart_items = header_data.get('_counterpart_items') if is_from_split else None
        cur_qty_map = {}
        other_qty_map = {}
        other_name_map = {}
        if counterpart_items is not None:
            use_bc_cmp = (
                all(str(x.get('barcode', '') or '').strip() for x in (items or []))
                and all(str(x.get('barcode', '') or '').strip() for x in (counterpart_items or []))
            )

            def _cmp_key(it_obj: dict):
                bc = str(it_obj.get('barcode', '') or '').strip()
                nm = ' '.join(str(it_obj.get('name', '') or '').strip().lower().split())
                return ('bc', bc) if (use_bc_cmp and bc) else ('nm', nm)

            for it_c in (items or []):
                ck = _cmp_key(it_c)
                cur_qty_map[ck] = cur_qty_map.get(ck, Decimal('0')) + FinancialEngine.to_decimal(it_c.get('qty', 0))
            for it_o in (counterpart_items or []):
                ok = _cmp_key(it_o)
                other_qty_map[ok] = other_qty_map.get(ok, Decimal('0')) + FinancialEngine.to_decimal(it_o.get('qty', 0))
                if ok not in other_name_map:
                    other_name_map[ok] = str(it_o.get('name', '') or '')

        rv_rows = []
        if items:
            for item in items:
                qty = FinancialEngine.to_decimal(item.get('qty', 0))
                price = FinancialEngine.to_decimal(item.get('price', 0))
                total_line = FinancialEngine.quantize_money(qty * price)

                mismatch_reason = ''
                if counterpart_items is not None:
                    ck = _cmp_key(item)
                    if ck not in other_qty_map:
                        mismatch_reason = "Absent dans l'autre bon"
                    elif abs(cur_qty_map.get(ck, Decimal('0')) - other_qty_map[ck]) > Decimal('0.0001'):
                        mismatch_reason = f'Écart Qté (Autre : {FinancialEngine.format_qty(other_qty_map[ck])})'

                if is_transfer or prefix in (DOC_BE, DOC_BS, DOC_DP):
                    sub_txt = f'Qté : {FinancialEngine.format_qty(qty)}'
                    sub_col = [0.0, 0.4, 0.8, 1]
                else:
                    sub_txt = f'{FinancialEngine.format_qty(qty)} x {FinancialEngine.format_money(price)} = {FinancialEngine.format_money(total_line)}'
                    sub_col = [0.42, 0.46, 0.52, 1]

                rv_rows.append({
                    'item_title': self.fix_text(item.get('name', '')),
                    'item_sub': sub_txt,
                    'sub_color': sub_col,
                    'err_text': mismatch_reason,
                    'is_info': False,
                })

            if counterpart_items is not None:
                for ok, o_qty in other_qty_map.items():
                    if ok not in cur_qty_map:
                        rv_rows.append({
                            'item_title': self.fix_text(other_name_map.get(ok, '')),
                            'item_sub': f'Qté autre bon : {FinancialEngine.format_qty(o_qty)}',
                            'sub_color': [0.42, 0.46, 0.52, 1],
                            'err_text': "Manquant dans ce bon",
                            'is_info': False,
                        })
        elif counterpart_items is not None and other_qty_map:
            for ok, o_qty in other_qty_map.items():
                rv_rows.append({
                    'item_title': self.fix_text(other_name_map.get(ok, '')),
                    'item_sub': f'Qté autre bon : {FinancialEngine.format_qty(o_qty)}',
                    'sub_color': [0.42, 0.46, 0.52, 1],
                    'err_text': "Manquant dans ce bon",
                    'is_info': False,
                })
        elif is_financial_op:
            note_txt = str(header_data.get('desc', '')).strip() or 'Opération financière (Caisse)'
            rv_rows.append({
                'item_title': self.fix_text(note_txt),
                'item_sub': 'Opération financière',
                'sub_color': [0.42, 0.46, 0.52, 1],
                'err_text': '',
                'is_info': True,
            })
        else:
            rv_rows.append({
                'item_title': 'Aucun article',
                'item_sub': '',
                'sub_color': [0.5, 0.5, 0.5, 1],
                'err_text': '',
                'is_info': True,
            })

        class _DetailsItemRow(RecycleDataViewBehavior, MDCard):
            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                self.orientation = 'horizontal'
                self.size_hint_y = None
                self.height = dp(86)
                self.radius = [10]
                self.elevation = 0
                self.line_width = 1
                self.padding = [dp(10), dp(6), dp(10), dp(6)]
                self.spacing = dp(8)

                txt_col = MDBoxLayout(orientation='vertical', size_hint_x=1, spacing=dp(2))
                self.lbl_name = MDLabel(
                    text='',
                    font_name='ArabicFont',
                    font_size='14.5sp',
                    bold=True,
                    theme_text_color='Primary',
                    halign='left',
                    valign='center',
                    max_lines=2,
                    shorten=True,
                    shorten_from='right',
                    size_hint_y=1,
                )
                self.lbl_name.bind(size=lambda inst, val: setattr(inst, 'text_size', val))

                self.lbl_sub = MDLabel(
                    text='',
                    font_name='ArabicFont',
                    font_size='13sp',
                    bold=True,
                    theme_text_color='Custom',
                    halign='left',
                    valign='center',
                    max_lines=1,
                    shorten=True,
                    size_hint_y=None,
                    height=dp(18),
                )
                self.lbl_err = MDLabel(
                    text='',
                    font_name='ArabicFont',
                    font_size='11.5sp',
                    bold=True,
                    theme_text_color='Custom',
                    text_color=(0.82, 0.12, 0.14, 1),
                    halign='left',
                    valign='center',
                    max_lines=1,
                    shorten=True,
                    size_hint_y=None,
                    height=0,
                    opacity=0,
                )
                txt_col.add_widget(self.lbl_name)
                txt_col.add_widget(self.lbl_sub)
                txt_col.add_widget(self.lbl_err)
                self.add_widget(txt_col)

                self.x_badge = MDCard(
                    size_hint=(None, None),
                    size=(dp(30), dp(30)),
                    radius=[15],
                    elevation=0,
                    md_bg_color=(1, 1, 1, 0.96),
                    line_color=(0.88, 0.62, 0.62, 1),
                    line_width=1,
                    pos_hint={'center_y': 0.5},
                    opacity=0,
                )
                x_fl = MDFloatLayout()
                x_fl.add_widget(
                    MDIcon(
                        icon='close-circle',
                        theme_text_color='Custom',
                        text_color=(0.86, 0.12, 0.14, 1),
                        font_size='22sp',
                        size_hint=(None, None),
                        size=(dp(24), dp(24)),
                        halign='center',
                        valign='middle',
                        pos_hint={'center_x': 0.5, 'center_y': 0.5},
                    )
                )
                self.x_badge.add_widget(x_fl)
                self.add_widget(self.x_badge)

            def refresh_view_attrs(self, rv, index, data):
                self.index = index
                err_txt = data.get('err_text', '')
                has_err = bool(err_txt)
                is_info = bool(data.get('is_info', False))

                self.lbl_name.text = data.get('item_title', '')
                self.lbl_name.halign = 'center' if (is_info and not data.get('item_sub')) else 'left'
                sub_txt = data.get('item_sub', '')
                self.lbl_sub.text = sub_txt
                self.lbl_sub.text_color = data.get('sub_color', [0.42, 0.46, 0.52, 1])
                self.lbl_sub.height = dp(18) if sub_txt else 0
                self.lbl_sub.opacity = 1 if sub_txt else 0

                if has_err:
                    self.md_bg_color = (1, 0.93, 0.93, 1)
                    self.line_color = (0.92, 0.70, 0.70, 1)
                    self.lbl_err.text = err_txt
                    self.lbl_err.height = dp(16)
                    self.lbl_err.opacity = 1
                    self.x_badge.size = (dp(30), dp(30))
                    self.x_badge.opacity = 1
                else:
                    self.md_bg_color = (0.97, 0.98, 0.99, 1) if is_info else (1, 1, 1, 1)
                    self.line_color = (0.90, 0.91, 0.94, 1)
                    self.lbl_err.text = ''
                    self.lbl_err.height = 0
                    self.lbl_err.opacity = 0
                    self.x_badge.size = (0, 0)
                    self.x_badge.opacity = 0

                return super().refresh_view_attrs(rv, index, {})

        rv_det = _SmoothRecycleView(size_hint=(1, 1))
        lm_det = RecycleBoxLayout(
            default_size=(None, dp(86)),
            default_size_hint=(1, None),
            size_hint_y=None,
            orientation='vertical',
            spacing=dp(5),
            padding=[dp(2), dp(2)],
        )
        lm_det.bind(minimum_height=lm_det.setter('height'))
        lm_det.viewclass = _DetailsItemRow
        rv_det.add_widget(lm_det)
        rv_det.viewclass = _DetailsItemRow
        content.add_widget(rv_det)
        self._preserve_rv_scroll_on_append(rv_det, rv_rows, reset=True)

        actions = MDBoxLayout(orientation='vertical', spacing=dp(8), size_hint=(1, None), adaptive_height=True, padding=[0, dp(4), 0, 0])
        export_row = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint=(1, None), height=dp(44))
        pdf_only_types = (DOC_FC, DOC_FP, DOC_FF, DOC_DP, DOC_BI, DOC_BE, DOC_BS)

        if prefix not in pdf_only_types and not is_from_split:
            p_data = dict(header_data)
            p_data['items'] = items
            p_data['doc_type'] = prefix
            btn_imp = self._ui_card_btn('IMP 80mm', (0.08, 0.45, 0.82, 1), icon='printer', height=44, radius=10, font_size='13.5sp')
            self._bind_bt_print_button(btn_imp, p_data, len(items), default_label='IMP 80mm')
            export_row.add_widget(btn_imp)

        sig_payload = {
            'id': header_data.get('id'),
            'type': DOC_TR if is_transfer else prefix,
            'desc': header_data.get('desc', ''),
            'time': header_data.get('time'),
            'entity': entity_name,
            'entity_id': header_data.get('entity_id'),
            'amount': header_data.get('amount'),
            'paid': header_data.get('paid_amount'),
            'timbre': str(timbre_to_show),
            'payment_method': header_data.get('payment_method', ''),
            'items': items,
        }
        export_row.add_widget(
            self._ui_card_btn(
                'PDF A4',
                (0.82, 0.2, 0.2, 1),
                icon='file-pdf-box',
                height=44,
                radius=10,
                font_size='13.5sp',
                on_release=lambda x: self._open_smart_pdf_dialog(header_data.get('id'), DOC_TR if is_transfer else prefix, header_data.get('desc', ''), sig_payload=sig_payload),
            )
        )
        actions.add_widget(export_row)

        if can_edit and is_online_mode and prefix != DOC_BI and not is_from_split:
            actions.add_widget(self._ui_card_btn('MODIFIER', (0.0, 0.58, 0.38, 1), icon='pencil-outline', height=44, radius=10, font_size='13.5sp', on_release=lambda x: self.load_server_transaction_for_edit(header_data, items)))
        elif not can_edit and not is_from_split:
            actions.add_widget(MDLabel(text='Modification impossible (date passée)', halign='center', theme_text_color='Error', font_style='Caption', size_hint_y=None, height=dp(18)))

        actions.add_widget(self._ui_card_btn('FERMER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), height=46, on_release=lambda x: self.srv_dialog.dismiss()))
        content.add_widget(actions)

        self.srv_dialog = MDDialog(
            title='',
            type='custom',
            content_cls=content,
            size_hint=(0.96, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.srv_dialog, top_pad=14, side_pad=14, bottom_pad=12, spacer_top=0)
        self.srv_dialog.open()

    def _get_download_fallback_dir(self) -> str:
        if platform == 'android':
            try:
                from jnius import autoclass
                env = autoclass('android.os.Environment')
                dl = env.getExternalStoragePublicDirectory(env.DIRECTORY_DOWNLOADS).getAbsolutePath()
                os.makedirs(dl, exist_ok=True)
                probe = os.path.join(dl, '.magpro_probe')
                with open(probe, 'w', encoding='utf-8') as f:
                    f.write('1')
                os.remove(probe)
                return dl
            except Exception:
                try:
                    if PythonActivity is not None:
                        from jnius import autoclass
                        env = autoclass('android.os.Environment')
                        ext_dl = PythonActivity.mActivity.getExternalFilesDir(env.DIRECTORY_DOWNLOADS)
                        if ext_dl is not None:
                            p = ext_dl.getAbsolutePath()
                            os.makedirs(p, exist_ok=True)
                            return p
                except Exception:
                    pass
                return self.user_data_dir
        dl = os.path.join(os.path.expanduser('~'), 'Downloads')
        os.makedirs(dl, exist_ok=True)
        return dl

    def _save_bytes_to_downloads(self, filename: str, raw_bytes: bytes, mime_type: str) -> tuple:
        if platform == 'android':
            try:
                from jnius import autoclass
                version_cls = autoclass('android.os.Build$VERSION')
                if version_cls.SDK_INT >= 29 and PythonActivity is not None:
                    MediaStoreDownloads = autoclass('android.provider.MediaStore$Downloads')
                    MediaColumns = autoclass('android.provider.MediaStore$MediaColumns')
                    ContentValues = autoclass('android.content.ContentValues')
                    Environment = autoclass('android.os.Environment')

                    values = ContentValues()
                    values.put(MediaColumns.DISPLAY_NAME, str(filename))
                    values.put(MediaColumns.MIME_TYPE, str(mime_type))
                    values.put(MediaColumns.RELATIVE_PATH, str(Environment.DIRECTORY_DOWNLOADS))

                    resolver = PythonActivity.mActivity.getContentResolver()
                    uri = resolver.insert(MediaStoreDownloads.EXTERNAL_CONTENT_URI, values)
                    if uri is not None:
                        out_stream = resolver.openOutputStream(uri)
                        if out_stream is not None:
                            try:
                                chunk_size = 16384
                                for i in range(0, len(raw_bytes), chunk_size):
                                    out_stream.write(raw_bytes[i:i + chunk_size])
                                out_stream.flush()
                            finally:
                                out_stream.close()
                            return f'Download/{filename}', uri
            except Exception as exc:
                if DEBUG:
                    print(f'[WARN] MediaStore save fallback: {exc}')

        out_dir = self._get_download_fallback_dir()
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, filename)
        with open(out_path, 'wb') as f:
            f.write(raw_bytes)
        return out_path, None

    def _share_or_open_exported_file(self, saved_path: str, saved_uri, mime_type: str, action: str = 'share'):
        if platform != 'android':
            try:
                if os.path.exists(saved_path):
                    if sys.platform.startswith('win'):
                        os.startfile(saved_path)
                    else:
                        webbrowser.open(saved_path)
            except Exception as exc:
                self.notify(f'Erreur ouverture : {exc}', 'error')
            return
        try:
            from jnius import autoclass, cast
            intent_cls = autoclass('android.content.Intent')
            str_cls = autoclass('java.lang.String')
            target_uri = saved_uri
            if target_uri is None:
                strict = autoclass('android.os.StrictMode')
                strict.setVmPolicy(autoclass('android.os.StrictMode$VmPolicy$Builder')().build())
                uri_cls = autoclass('android.net.Uri')
                file_cls = autoclass('java.io.File')
                target_uri = uri_cls.fromFile(file_cls(saved_path))

            if action == 'view':
                intent = intent_cls(intent_cls.ACTION_VIEW)
                intent.setDataAndType(target_uri, mime_type)
                intent.addFlags(intent_cls.FLAG_GRANT_READ_URI_PERMISSION | intent_cls.FLAG_ACTIVITY_NEW_TASK)
                cast('android.app.Activity', PythonActivity.mActivity).startActivity(intent)
            else:
                intent = intent_cls(intent_cls.ACTION_SEND)
                intent.setType(mime_type)
                intent.putExtra(intent_cls.EXTRA_STREAM, cast('android.os.Parcelable', target_uri))
                intent.addFlags(intent_cls.FLAG_GRANT_READ_URI_PERMISSION)
                try:
                    clip_cls = autoclass('android.content.ClipData')
                    intent.setClipData(clip_cls.newRawUri(str_cls(''), target_uri))
                except Exception:
                    pass
                chooser = intent_cls.createChooser(intent, str_cls(f'Partager : {os.path.basename(saved_path)}'))
                chooser.addFlags(intent_cls.FLAG_GRANT_READ_URI_PERMISSION)
                cast('android.app.Activity', PythonActivity.mActivity).startActivity(chooser)
        except Exception as exc:
            self.notify(f'Erreur partage/ouverture : {exc}', 'error')

    def _check_pdf_exists(self, saved_path: str, uri_str: str) -> bool:
        if uri_str and platform == 'android' and PythonActivity is not None:
            try:
                from jnius import autoclass
                uri_obj = autoclass('android.net.Uri').parse(uri_str)
                resolver = PythonActivity.mActivity.getContentResolver()
                stream = resolver.openInputStream(uri_obj)
                if stream is not None:
                    stream.close()
                    return True
            except Exception:
                return False
        return bool(saved_path and os.path.exists(saved_path))

    def _get_temp_share_path(self, fname: str) -> str:
        base_dir = self.user_data_dir
        if platform == 'android' and PythonActivity is not None:
            try:
                ext_cache = PythonActivity.mActivity.getExternalCacheDir()
                if ext_cache is not None:
                    base_dir = ext_cache.getAbsolutePath()
            except Exception:
                pass
        share_dir = os.path.join(base_dir, 'share_tmp')
        os.makedirs(share_dir, exist_ok=True)
        for old_f in os.listdir(share_dir):
            try:
                os.remove(os.path.join(share_dir, old_f))
            except Exception:
                pass
        return os.path.join(share_dir, fname)

    def _open_smart_pdf_dialog(self, trans_id, doc_type: str, file_name_hint: str, sig_payload: dict | None = None):
        if getattr(self, 'smart_pdf_dialog', None):
            try:
                self.smart_pdf_dialog.dismiss()
            except Exception:
                pass

        safe_name = re.sub(r'[\\/:*?"<>|\r\n\t]+', '_', str(file_name_hint or f'{doc_type}_{trans_id}')).strip()
        if not safe_name:
            safe_name = f'{doc_type}_{trans_id}'
        fname = f'{safe_name}.pdf'

        doc_sig = hashlib.sha256(
            json.dumps(sig_payload or {'id': trans_id, 'type': doc_type, 'hint': safe_name}, sort_keys=True, default=str).encode('utf-8')
        ).hexdigest()
        state_key = f'pdf_state_{doc_type}_{trans_id}'
        cached = self.store.get(state_key) if self.store and self.store.exists(state_key) else {}

        is_downloaded_fresh = (
            isinstance(cached, dict)
            and cached.get('sig') == doc_sig
            and self._check_pdf_exists(cached.get('path', ''), cached.get('uri', ''))
        )

        state_box = {
            'ready': is_downloaded_fresh,
            'path': cached.get('path', '') if is_downloaded_fresh else '',
            'uri_str': cached.get('uri', '') if is_downloaded_fresh else '',
            'fname': cached.get('fname', fname) if is_downloaded_fresh else fname,
            'busy': False,
            'dismissed': False,
        }

        content = MDBoxLayout(orientation='vertical', spacing=dp(12), size_hint_y=None, adaptive_height=True, padding=[0, dp(2), 0, dp(2)])
        badge = self._ui_icon_pill(
            'file-check-outline' if is_downloaded_fresh else 'file-pdf-box',
            (0.90, 0.98, 0.92, 1) if is_downloaded_fresh else (1, 0.93, 0.93, 1),
            (0.04, 0.62, 0.25, 1) if is_downloaded_fresh else (0.82, 0.16, 0.16, 1),
            size_dp=56,
            radius=28,
            icon_size='28sp',
        )
        badge.pos_hint = {'center_x': 0.5}
        content.add_widget(badge)

        content.add_widget(MDLabel(text='Document PDF A4', halign='center', font_style='H6', bold=True, theme_text_color='Primary', size_hint_y=None, height=dp(28)))

        info_card = MDCard(orientation='vertical', padding=[dp(12), dp(10)], spacing=dp(6), radius=[12], elevation=0, md_bg_color=(0.95, 0.97, 1, 1), line_color=(0.84, 0.88, 0.95, 1), line_width=1, size_hint_y=None, adaptive_height=True)
        lbl_status = self._ui_wrap_label(
            f"Déjà téléchargé : {self.fix_text(state_box['fname'])}" if is_downloaded_fresh else f'Document {self.fix_text(safe_name)} prêt à télécharger ou partager.',
            font_style='Caption',
            bold=True,
            theme_color='Secondary',
            min_h=18,
        )
        info_card.add_widget(lbl_status)
        content.add_widget(info_card)

        btn_primary = self._ui_card_btn(
            'OUVRIR' if is_downloaded_fresh else 'TÉLÉCHARGER',
            (0.09, 0.44, 0.84, 1) if is_downloaded_fresh else (0.04, 0.62, 0.25, 1),
            icon='file-eye-outline' if is_downloaded_fresh else 'download',
            size_hint_x=0.54,
            height=48,
            font_size='12.5sp',
            elevation=1,
        )
        btn_share = self._ui_card_btn(
            'PARTAGER',
            (0.0, 0.55, 0.62, 1),
            icon='share-variant',
            size_hint_x=0.46,
            height=48,
            font_size='12.5sp',
            elevation=1,
        )

        def _parse_uri(uri_str: str):
            if uri_str and platform == 'android':
                try:
                    from jnius import autoclass
                    return autoclass('android.net.Uri').parse(uri_str)
                except Exception:
                    return None
            return None

        def _mark_downloaded(f_nm: str, saved_path: str, saved_uri):
            uri_str = str(saved_uri.toString()) if saved_uri is not None else ''
            if self.store:
                self.store.put(state_key, sig=doc_sig, path=saved_path, uri=uri_str, fname=f_nm)
            state_box['ready'] = True
            state_box['path'] = saved_path
            state_box['uri_str'] = uri_str
            state_box['fname'] = f_nm

            btn_primary.md_bg_color = (0.09, 0.44, 0.84, 1)
            btn_primary._lbl.text = 'OUVRIR'
            btn_primary._ico.icon = 'file-eye-outline'
            if hasattr(badge, '_bg_color_instr') and badge._bg_color_instr:
                badge._bg_color_instr.rgba = (0.90, 0.98, 0.92, 1)
            badge._ico.icon = 'file-check-outline'
            badge._ico.text_color = (0.04, 0.62, 0.25, 1)
            lbl_status.text = f'Enregistré dans Téléchargements : {self.fix_text(f_nm)}'

        def _download_from_server(then_action: str | None = None):
            if not self.is_server_reachable:
                self.notify('Non connecté au serveur', 'error')
                return
            if state_box['busy'] or getattr(self, '_is_downloading_pdf', False):
                self.notify('Téléchargement déjà en cours...', 'warning')
                return
            state_box['busy'] = True
            self._is_downloading_pdf = True
            btn_primary.disabled = True
            btn_share.disabled = True
            self.notify('Génération du PDF...', 'info')

            safe_tid = urllib.parse.quote(str(trans_id))
            safe_dtype = urllib.parse.quote(str(doc_type or ''))
            url = f'{self.api_base}/api/download_pdf?id={safe_tid}&type={safe_dtype}'
            headers = ApiClient.build_headers()

            def _worker():
                err_msg = ''
                err_level = 'error'
                saved_path = ''
                saved_uri = None
                try:
                    with requests.get(
                        url,
                        headers=headers,
                        stream=True,
                        timeout=(10, 45),
                        verify=False,
                    ) as response:
                        if response.status_code == 200:
                            ctype = str(response.headers.get('Content-Type', '') or '').lower()
                            if 'application/json' in ctype:
                                try:
                                    err_json = response.json()
                                    raw_err = err_json.get('message') or err_json.get('error') or ''
                                except Exception:
                                    raw_err = ''
                                err_msg = ServerProtocol.translate_server_error_fr(
                                    raw_err or 'Erreur serveur lors de la génération du PDF.'
                                )
                            else:
                                buf = bytearray()
                                for chunk in response.iter_content(chunk_size=8192):
                                    if chunk:
                                        buf.extend(chunk)
                                raw_bytes = bytes(buf)
                                if not raw_bytes.startswith(b'%PDF'):
                                    err_msg = "Le fichier reçu du serveur n'est pas un PDF valide."
                                else:
                                    saved_path, saved_uri = self._save_bytes_to_downloads(fname, raw_bytes, 'application/pdf')
                        else:
                            raw_err = ''
                            try:
                                err_json = response.json()
                                if isinstance(err_json, dict):
                                    raw_err = err_json.get('message') or err_json.get('error') or ''
                            except Exception:
                                pass
                            if raw_err:
                                err_msg = ServerProtocol.translate_server_error_fr(raw_err)
                            elif response.status_code == 403:
                                err_msg = 'Accès refusé : Code PIN serveur invalide.'
                            elif response.status_code == 401:
                                err_msg = 'Authentification requise ou refusée.'
                            elif response.status_code == 404:
                                err_msg = 'Document introuvable sur le serveur.'
                                err_level = 'warning'
                            else:
                                err_msg = f'Erreur serveur ({response.status_code})'
                except requests.exceptions.Timeout:
                    err_msg = "Délai d'attente dépassé lors du téléchargement."
                except requests.exceptions.ConnectionError:
                    err_msg = 'Serveur inaccessible ou connexion interrompue.'
                except Exception as exc:
                    err_msg = f'Erreur sauvegarde : {exc}'

                def _finish_ui(dt):
                    self._is_downloading_pdf = False
                    state_box['busy'] = False
                    btn_primary.disabled = False
                    btn_share.disabled = False
                    if err_msg:
                        self.notify(err_msg, err_level)
                        return
                    _mark_downloaded(fname, saved_path, saved_uri)
                    self.notify(f'PDF enregistré : {fname}', 'success')
                    if state_box['dismissed']:
                        return
                    if then_action == 'share':
                        self._share_or_open_exported_file(saved_path, saved_uri, 'application/pdf', action='share')
                    elif then_action == 'view':
                        self._share_or_open_exported_file(saved_path, saved_uri, 'application/pdf', action='view')

                Clock.schedule_once(_finish_ui, 0)

            threading.Thread(target=_worker, daemon=True).start()

        def _on_primary_tap(*args):
            if state_box['busy']:
                return
            if state_box['ready'] and self._check_pdf_exists(state_box['path'], state_box['uri_str']):
                self._share_or_open_exported_file(state_box['path'], _parse_uri(state_box['uri_str']), 'application/pdf', action='view')
            else:
                _download_from_server(then_action=None)

        def _on_share_tap(*args):
            if state_box['busy']:
                return
            if state_box['ready'] and self._check_pdf_exists(state_box['path'], state_box['uri_str']):
                self._share_or_open_exported_file(state_box['path'], _parse_uri(state_box['uri_str']), 'application/pdf', action='share')
            else:
                _download_from_server(then_action='share')

        btn_primary.bind(on_release=_on_primary_tap)
        btn_share.bind(on_release=_on_share_tap)

        actions_row = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint=(1, None), height=dp(48))
        actions_row.add_widget(btn_primary)
        actions_row.add_widget(btn_share)
        content.add_widget(actions_row)

        content.add_widget(
            self._ui_card_btn(
                'FERMER',
                (0.92, 0.93, 0.95, 1),
                text_color=(0.35, 0.35, 0.4, 1),
                height=44,
                on_release=lambda x: self.smart_pdf_dialog.dismiss() if getattr(self, 'smart_pdf_dialog', None) else None,
            )
        )

        self.smart_pdf_dialog = MDDialog(
            title='',
            type='custom',
            content_cls=content,
            radius=[20, 20, 20, 20],
            size_hint=(0.94, None),
            buttons=[],
        )
        self.smart_pdf_dialog.bind(on_dismiss=lambda *_: state_box.__setitem__('dismissed', True))
        self._fit_dialog(self.smart_pdf_dialog, top_pad=16, side_pad=14, bottom_pad=14, spacer_top=0)
        self.smart_pdf_dialog.open()

    def download_server_pdf(self, trans_id, doc_type: str, file_name_hint: str):
        self._open_smart_pdf_dialog(trans_id, doc_type, file_name_hint)

    def confirm_delete_server_transaction(self, item_data: dict):
        is_transfer = item_data.get('is_transfer', False)
        msg = "Supprimer ce transfert de stock ?\nLes quantités seront restituées à l'origine." if is_transfer else 'Êtes-vous sûr de vouloir supprimer cette opération ?\nLe stock et le solde seront ajustés.'
        self.confirm_del_dialog = self._ui_confirm_dialog(
            title='Confirmer la suppression',
            message=msg,
            confirm_text='SUPPRIMER',
            cancel_text='NON',
            icon='trash-can-outline',
            confirm_icon='trash-can-outline',
            on_confirm=lambda: self._execute_delete(item_data),
        )

    def _execute_delete(self, item_data: dict):
        if self.srv_dialog:
            self.srv_dialog.dismiss()
        trans_id = item_data['id']
        is_transfer = item_data.get('is_transfer', False)

        def _on_ok(req, res):
            if isinstance(res, dict) and res.get('status') == 'error':
                self.show_server_error_dialog('Suppression refusée', ServerProtocol.translate_server_error_fr(res.get('message', '')))
                return
            self.notify('Supprimé avec succès', 'success')
            self.fetch_dashboard_stats()
            self.fetch_admin_stats()
            if getattr(self, 'pending_dialog', None) and self.pending_dialog.parent:
                self.refresh_history_list()
            if getattr(self, 'split_hist_dialog', None) and self.split_hist_dialog.parent:
                self._trigger_split_fetch()
            if getattr(self, 'entity_hist_dialog', None) and self.entity_hist_dialog.parent and getattr(self, 'history_target_entity', None):
                s_d = getattr(self, '_eh_start_d', datetime.now().date())
                e_d = getattr(self, '_eh_end_d', datetime.now().date())
                self._process_entity_history_data(s_d, e_d)
            if getattr(self, 'mgmt_dialog', None) and self.mgmt_dialog.parent:
                self.fetch_entities(self.current_entity_type_mgmt)

        def _on_fail(req, err):
            _, msg = ApiClient.extract_error_message(req, err)
            self.show_server_error_dialog('Échec suppression', msg)

        UrlRequest(
            f'{self.api_base}/api/delete_transaction',
            req_body=json.dumps({'server_id': trans_id, 'is_transfer': is_transfer}),
            method='POST',
            on_success=_on_ok,
            on_failure=_on_fail,
            on_error=_on_fail,
        )

    def load_server_transaction_for_edit(self, header_data: dict, items: list):
        if not self.is_server_reachable or self.is_offline_mode:
            self.notify('Modification impossible en mode hors ligne.', 'error')
            return

        if not self.all_clients and self.cache_store.exists('clients'):
            self.all_clients = self.cache_store.get('clients').get('data', [])
        if not self.all_suppliers and self.cache_store.exists('suppliers'):
            self.all_suppliers = self.cache_store.get('suppliers').get('data', [])

        self.current_editing_date = header_data.get('time') or header_data.get('timestamp')
        search_name = str(header_data.get('entity', '')).strip()
        search_id = header_data.get('entity_id')
        prefix = str(header_data.get('desc', ''))[:2].upper()

        mode_map = {
            DOC_BV: 'sale', DOC_BA: 'purchase', DOC_RC: 'return_sale', DOC_RF: 'return_purchase',
            DOC_TR: 'transfer', DOC_FC: 'invoice_sale', DOC_FP: 'proforma', DOC_FF: 'invoice_purchase',
            DOC_DP: 'order_purchase', DOC_BI: 'purchase', DOC_BE: 'stock_in', DOC_BS: 'stock_out',
        }
        mode = mode_map.get(prefix)
        is_sale_mode = mode in ('sale', 'return_sale', 'invoice_sale', 'proforma', 'stock_out')

        ent_pool = (self.all_clients if is_sale_mode else self.all_suppliers) if mode else (self.all_clients + self.all_suppliers)
        found_entity = None
        if search_id:
            found_entity = next((e for e in ent_pool if str(e.get('id')) == str(search_id)), None)
        if not found_entity and search_name and not ServerProtocol.is_default_entity_name(search_name):
            s_low = search_name.lower()
            found_entity = next((e for e in ent_pool if str(e.get('name', '')).strip().lower() == s_low), None)

        amount = float(header_data.get('amount', 0))
        full_desc = str(header_data.get('desc', '')).lower()
        is_simple = not mode or not items

        self._edit_return_context = {
            'from_simple': is_simple,
            'header_data': dict(header_data),
            'reopen_pending': bool(getattr(self, 'pending_dialog', None) and self.pending_dialog.parent),
            'pending_state': {
                'start': getattr(self, 'history_view_start', None),
                'end': getattr(self, 'history_view_end', None),
                'filter': getattr(self, 'current_history_filter', 'ALL'),
                'period_key': getattr(self, '_hist_period_key', 'auj'),
            },
            'reopen_entity_hist': bool(getattr(self, 'entity_hist_dialog', None) and self.entity_hist_dialog.parent),
            'entity_hist_target': dict(getattr(self, 'history_target_entity', {}) or {}),
            'entity_hist_state': {
                'start': getattr(self, '_eh_start_d', None),
                'end': getattr(self, '_eh_end_d', None),
                'filter': getattr(self, 'current_eh_filter', 'ALL'),
                'period_key': getattr(self, '_eh_period_key', 'auj'),
            },
            'reopen_mgmt': bool(getattr(self, 'mgmt_dialog', None) and self.mgmt_dialog.parent),
            'mgmt_type': self.current_entity_type_mgmt,
        }

        if is_simple:
            if getattr(self, 'srv_dialog', None):
                try:
                    self.srv_dialog.dismiss()
                except Exception:
                    pass
            is_supp_op = any(k in full_desc for k in ('règlement', 'reglement', 'سداد', 'fournisseur'))
            if found_entity and any(s['id'] == found_entity['id'] for s in self.all_suppliers):
                is_supp_op = True
            self.current_mode = 'supplier_payment' if is_supp_op else 'client_payment'
            self.editing_transaction_key = 'SERVER_EDIT_MODE'
            self.current_editing_server_id = header_data['id']
            self.selected_entity = found_entity or {'id': search_id, 'name': search_name or 'Tiers'}
            self.show_simple_payment_dialog(amount=-amount)
            return

        for d_attr in ('srv_dialog', 'entity_hist_dialog', 'mgmt_dialog', 'pending_dialog', 'split_hist_dialog'):
            dlg = getattr(self, d_attr, None)
            if dlg:
                try:
                    dlg.dismiss()
                except Exception:
                    pass

        self.open_mode(mode, skip_dialog=True)
        if prefix == DOC_BI:
            self.original_doc_type = DOC_BI
        if found_entity:
            self.selected_entity = {
                'id': found_entity['id'],
                'name': found_entity['name'],
                'category': ServerProtocol.to_ui_price_category(found_entity.get('price_category', 'Détail')),
            }
        elif search_name:
            self.selected_entity = {'id': None, 'name': search_name, 'category': 'Détail'}
        else:
            self.selected_entity = {'id': None, 'name': 'COMPTOIR', 'category': 'Détail'}

        if hasattr(self, 'prod_toolbar') and mode not in ('transfer', 'manage_products'):
            is_supp = mode in ('purchase', 'return_purchase', 'invoice_purchase', 'order_purchase', 'stock_in')
            self.prod_toolbar.subtitle = f"{'Fournisseur' if is_supp else 'Client'} : {self.fix_text(self.selected_entity.get('name', ''))}"

        raw_loc = str(header_data.get('purchase_location') or header_data.get('location') or header_data.get('source_location') or LOC_STORE).lower().strip()
        self.selected_location = LOC_WAREHOUSE if any(k in raw_loc for k in ('warehouse', 'depot', 'dépôt', 'unload')) else LOC_STORE

        self.cart = [
            {
                'id': item['id'],
                'name': item['name'],
                'price': float(item['price']),
                'qty': float(item['qty']),
                'tva': float(item.get('tva', 0)),
                'original_server_qty': float(item['qty']),
            }
            for item in items
        ]
        self.editing_transaction_key = 'SERVER_EDIT_MODE'
        self.current_editing_server_id = header_data['id']
        self.editing_payment_amount = float(header_data.get('paid_amount', 0) or 0)
        p_info = header_data.get('payment_info', {})
        self.editing_payment_method = p_info.get('method') or header_data.get('payment_method', '')
        self._hide_cart_products_from_rv()
        self.update_cart_button()
        self.notify('Modification : données chargées', 'success')
        self.open_cart_screen()

    def _reopen_after_edit(self, edit_ctx: dict, server_id, fallback_data: dict = None):
        if not edit_ctx:
            return
        if edit_ctx.get('from_simple'):
            if getattr(self, 'pending_dialog', None) and self.pending_dialog.parent:
                self.refresh_history_list()
            if getattr(self, 'entity_hist_dialog', None) and self.entity_hist_dialog.parent and getattr(self, 'history_target_entity', None):
                s_d = getattr(self, '_eh_start_d', datetime.now().date())
                e_d = getattr(self, '_eh_end_d', datetime.now().date())
                self._process_entity_history_data(s_d, e_d)
            if getattr(self, 'mgmt_dialog', None) and self.mgmt_dialog.parent:
                self.fetch_entities(self.current_entity_type_mgmt)
        else:
            if edit_ctx.get('reopen_mgmt'):
                self.open_entity_manager(edit_ctx.get('mgmt_type', 'account'))
            if edit_ctx.get('reopen_entity_hist') and edit_ctx.get('entity_hist_target'):
                eh_st = edit_ctx.get('entity_hist_state') or {}
                self.open_entity_history_dialog(
                    edit_ctx['entity_hist_target'],
                    initial_start=eh_st.get('start'),
                    initial_end=eh_st.get('end'),
                    initial_filter=eh_st.get('filter', 'ALL'),
                    initial_period_key=eh_st.get('period_key', 'auj'),
                )
            elif edit_ctx.get('reopen_pending'):
                p_st = edit_ctx.get('pending_state') or {}
                self.show_pending_dialog(
                    initial_start=p_st.get('start'),
                    initial_end=p_st.get('end'),
                    initial_filter=p_st.get('filter', 'ALL'),
                    initial_period_key=p_st.get('period_key', 'auj'),
                )

        orig_header = dict(edit_ctx.get('header_data') or {})
        target_id = server_id or orig_header.get('id')
        if not target_id:
            return

        fb = dict(fallback_data or {})
        is_tr = bool(orig_header.get('is_transfer', False) or fb.get('doc_type') == DOC_TR)
        ts_raw = str(fb.get('timestamp') or orig_header.get('time') or datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        date_part = ts_raw.split(' ')[0]

        def _build_fallback_header() -> dict:
            fh = dict(orig_header)
            fh['id'] = target_id
            if edit_ctx.get('from_simple'):
                amt_v = FinancialEngine.to_decimal(fb.get('amount', 0))
                fh['amount'] = -float(amt_v)
                c_lbl = str(fb.get('custom_label', '')).strip()
                u_nm = str(fb.get('user_name') or self.current_user_name)
                n_val = str(fb.get('note', '')).strip()
                if n_val and n_val != u_nm:
                    fh['desc'] = n_val
                elif c_lbl:
                    fh['desc'] = f'{c_lbl} ({u_nm})'
            else:
                p_info = fb.get('payment_info') or {}
                if 'total' in p_info:
                    fh['amount'] = float(p_info.get('total', fh.get('amount', 0)))
                if 'amount' in p_info:
                    fh['paid_amount'] = float(p_info.get('amount', fh.get('paid_amount', 0)))
                if 'method' in p_info:
                    fh['payment_method'] = p_info.get('method', '')
            return fh

        base_api = self.api_base
        hdrs = ApiClient.build_headers()

        def _worker():
            fresh_header = None
            det_res = None
            try:
                r_hist = requests.get(
                    f'{base_api}/api/history?start_date={date_part}&end_date={date_part}',
                    headers=hdrs,
                    timeout=10,
                    verify=False,
                )
                if r_hist.status_code == 200:
                    hist_list = r_hist.json()
                    if isinstance(hist_list, list):
                        for it in hist_list:
                            if str(it.get('id')) == str(target_id) and bool(it.get('is_transfer', False)) == is_tr:
                                fresh_header = it
                                break
            except Exception:
                pass

            if fresh_header is None:
                fresh_header = _build_fallback_header()

            is_tr_str = 'true' if is_tr else 'false'
            try:
                r_det = requests.get(
                    f'{base_api}/api/get_transaction_details?id={target_id}&is_transfer={is_tr_str}',
                    headers=hdrs,
                    timeout=10,
                    verify=False,
                )
                if r_det.status_code == 200:
                    j = r_det.json()
                    if isinstance(j, dict) and j.get('status') != 'error':
                        det_res = j
            except Exception:
                pass

            if det_res is None:
                det_res = {
                    'items': list(fb.get('items') or []),
                    'paid_amount': fresh_header.get('paid_amount', 0),
                    'payment_method': fresh_header.get('payment_method', ''),
                    'final_total': fresh_header.get('amount', 0),
                    'stamp_duty': (fb.get('payment_info') or {}).get('timbre', 0),
                }

            for k in ('purchase_location', 'location', 'source_location', 'payment_method', 'paid_amount'):
                if k in det_res and det_res.get(k) is not None:
                    fresh_header[k] = det_res[k]

            Clock.schedule_once(lambda dt: self.show_server_transaction_details(fresh_header, det_res), 0)

        threading.Thread(target=_worker, daemon=True).start()

    def open_remote_transfer_selector(self, mode_transfert='remote_transfer_out', instance=None):
        if not self.is_server_reachable:
            self.notify("Vous devez d'abord être connecté à votre serveur principal.", 'error')
            return
        data = self.store.get('servers_config')
        servers = data.get('list', [])
        active_index = data.get('active_index', 0)

        meta = {
            'remote_transfer_out': ('Envoyer Stock -> Magasin', (0.07, 0.40, 0.82, 1), (0.93, 0.96, 1, 1)),
            'remote_transfer_in': ('Recevoir Stock <- Magasin', (0.04, 0.58, 0.22, 1), (0.91, 0.98, 0.93, 1)),
            'remote_return_client': ('Retour Entrant <- Magasin', (0.85, 0.08, 0.08, 1), (1, 0.90, 0.90, 1)),
            'remote_return_supplier': ('Retour Sortant -> Magasin', (0.52, 0.14, 0.68, 1), (0.96, 0.93, 1, 1)),
            'remote_history': ('Suivi Miroir des Transferts', (0.4, 0.2, 0.65, 1), (0.95, 0.92, 1, 1)),
            'remote_stock_view': ('Stock des Magasins', (0.09, 0.44, 0.84, 1), (0.91, 0.95, 1, 1)),
        }
        dialog_title, theme_color, bg_color = meta.get(mode_transfert, meta['remote_transfer_out'])

        current_name = servers[active_index].get('name', 'Magasin Principal') if active_index < len(servers) else 'Magasin Principal'
        remote_servers = sorted([(i, srv) for i, srv in enumerate(servers) if i != active_index], key=lambda it: str(it[1].get('name', '')).lower())

        content = MDBoxLayout(orientation='vertical', size_hint_y=None, height=min(dp(630), Window.height * 0.86), spacing=dp(8), padding=[0, dp(2), 0, 0])

        def _trigger_refresh(x=None):
            if getattr(self, 'is_refreshing_transfer', False):
                return
            self.is_refreshing_transfer = True
            if hasattr(self, 'btn_refresh_transfer'):
                self.btn_refresh_transfer.disabled = True
            for idx, lbl in self.remote_servers_status_labels.items():
                lbl.text = 'Recherche...'
                lbl.text_color = (0.5, 0.5, 0.5, 1)
                if idx in self.ping_icons:
                    self.ping_icons[idx].text_color = (0.5, 0.5, 0.5, 1)
            self._ping_remote_servers_async(remote_servers)

        header_card = MDCard(orientation='horizontal', padding=[dp(12), dp(4), dp(6), dp(4)], spacing=dp(10), size_hint_y=None, height=dp(46), md_bg_color=bg_color, line_color=(theme_color[0], theme_color[1], theme_color[2], 0.25), line_width=1, radius=[11], elevation=0)
        header_card.add_widget(self._ui_icon_pill('store-check', (1, 1, 1, 0.85), theme_color, size_dp=32, radius=9, icon_size='19sp'))
        header_card.add_widget(MDLabel(text=self.fix_text(current_name), bold=True, font_size='14.5sp', pos_hint={'center_y': 0.5}, theme_text_color='Custom', text_color=theme_color))
        self.btn_refresh_transfer = self._ui_icon_pill('refresh', (1, 1, 1, 0.85), self.theme_cls.primary_color, on_release=_trigger_refresh, size_dp=32, radius=9, icon_size='18sp')
        header_card.add_widget(self.btn_refresh_transfer)
        content.add_widget(header_card)

        scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
        list_layout = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(7), padding=[dp(2), dp(2), dp(2), dp(4)])
        self.ping_icons = {}
        self.remote_servers_status = {}
        self.remote_servers_urls = {}
        self.remote_servers_status_labels = {}

        for i, srv in remote_servers:
            display_name = srv.get('name', 'Magasin Inconnu')
            card = MDCard(
                orientation='horizontal',
                size_hint_y=None,
                height=dp(54),
                padding=[dp(12), 0, dp(12), 0],
                spacing=dp(10),
                radius=[12],
                elevation=0,
                md_bg_color=(0.985, 0.99, 1, 1),
                line_color=(0.87, 0.89, 0.94, 1),
                line_width=1,
                ripple_behavior=True,
            )

            def _on_item_click(x, target=srv, srv_index=i):
                is_online = self.remote_servers_status.get(srv_index, False)
                working_url = self.remote_servers_urls.get(srv_index, '')
                if is_online and working_url:
                    self.start_remote_transfer_mode(target, working_url, mode_transfert)
                else:
                    self._ui_info_dialog(
                        title='Connexion impossible',
                        message=f"Le magasin '{target.get('name')}' est actuellement HORS LIGNE.\nL'opération est impossible.",
                        icon='wifi-off',
                        markup=False,
                    )

            card.bind(on_release=_on_item_click)
            icon = MDIcon(icon='circle', theme_text_color='Custom', text_color=(0.5, 0.5, 0.5, 1), font_size='15sp', pos_hint={'center_y': 0.5}, size_hint_x=None, width=dp(20))
            self.ping_icons[i] = icon
            card.add_widget(icon)
            card.add_widget(MDLabel(text=self.fix_text(display_name), bold=True, font_style='Subtitle2', font_size='14.5sp', max_lines=1, shorten=True, theme_text_color='Primary', pos_hint={'center_y': 0.5}, size_hint_x=0.64))
            lbl_status = MDLabel(text='Recherche...', font_style='Caption', font_size='12sp', bold=True, theme_text_color='Custom', text_color=(0.5, 0.5, 0.5, 1), halign='right', pos_hint={'center_y': 0.5}, size_hint_x=0.36)
            self.remote_servers_status_labels[i] = lbl_status
            card.add_widget(lbl_status)
            self.remote_servers_status[i] = False
            list_layout.add_widget(card)

        if not remote_servers:
            list_layout.add_widget(MDLabel(text='Aucun autre magasin enregistré.', halign='center', theme_text_color='Hint'))

        scroll.add_widget(list_layout)
        content.add_widget(scroll)
        content.add_widget(self._ui_card_btn('ANNULER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), height=44, on_release=lambda x: self.remote_transfer_dialog.dismiss()))

        self.remote_transfer_dialog = MDDialog(
            title=dialog_title,
            type='custom',
            content_cls=content,
            size_hint=(0.96, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.remote_transfer_dialog, top_pad=14, side_pad=12, bottom_pad=12, spacer_top=4)
        self.remote_transfer_dialog.open()
        _trigger_refresh()

    def _ping_remote_servers_async(self, remote_servers: list):
        self.transfer_stores_total = len(remote_servers)
        self.transfer_stores_done = 0
        for item in remote_servers:
            threading.Thread(target=self._fast_transfer_ping_thread, args=(item,), daemon=True).start()

        def _force_unlock(dt):
            self.is_refreshing_transfer = False
            if hasattr(self, 'btn_refresh_transfer'):
                self.btn_refresh_transfer.disabled = False
            for idx, lbl in getattr(self, 'remote_servers_status_labels', {}).items():
                if lbl.text == 'Recherche...':
                    self._update_remote_server_ui(idx, False, '')

        self.transfer_failsafe_event = Clock.schedule_once(_force_unlock, 4.0)

    def _fast_transfer_ping_thread(self, item):
        i, srv = item
        urls = ApiClient.candidate_urls(srv.get('local_ip', ''), srv.get('ext_ip', ''), '/api/ping')
        headers = ApiClient.build_headers(pin=srv.get('pin', ''), extra={'Connection': 'close'})
        is_online = False
        working_url = ''
        for url in urls:
            try:
                res = requests.get(url, headers=headers, timeout=1.5, verify=False, allow_redirects=True)
                if res.status_code == 200:
                    is_online = True
                    working_url = res.url.replace('/api/ping', '/api/submit_order')
                    break
            except Exception:
                continue
        Clock.schedule_once(lambda dt: self._handle_transfer_ping_result(i, is_online, working_url), 0)

    def _handle_transfer_ping_result(self, index: int, is_online: bool, working_url: str):
        self._update_remote_server_ui(index, is_online, working_url)
        self.transfer_stores_done = getattr(self, 'transfer_stores_done', 0) + 1
        if self.transfer_stores_done >= getattr(self, 'transfer_stores_total', 0):
            self.is_refreshing_transfer = False
            if hasattr(self, 'btn_refresh_transfer'):
                self.btn_refresh_transfer.disabled = False
            if getattr(self, 'transfer_failsafe_event', None):
                self.transfer_failsafe_event.cancel()

    @mainthread
    def _update_remote_server_ui(self, index: int, is_online: bool, working_url: str):
        if not getattr(self, 'remote_transfer_dialog', None) or not self.remote_transfer_dialog.parent:
            return
        icon = self.ping_icons.get(index)
        lbl = self.remote_servers_status_labels.get(index)
        if not icon or not lbl:
            return
        self.remote_servers_status[index] = is_online
        if is_online:
            self.remote_servers_urls[index] = working_url
            icon.text_color = (0, 0.75, 0.25, 1)
            lbl.text = 'En ligne'
            lbl.text_color = (0.04, 0.62, 0.25, 1)
        else:
            self.remote_servers_urls[index] = ''
            icon.text_color = (0.82, 0.12, 0.12, 1)
            lbl.text = 'Hors Ligne'
            lbl.text_color = (0.5, 0.5, 0.5, 1)

    def start_remote_transfer_mode(self, target_server: dict, working_url: str, mode_transfert: str):
        if getattr(self, 'remote_transfer_dialog', None):
            self.remote_transfer_dialog.dismiss()
            self.remote_transfer_dialog = None
        if mode_transfert == 'remote_stock_view':
            self.fetch_and_show_remote_stock(target_server, working_url)
            return
        if mode_transfert == 'remote_history':
            self.show_split_history_dialog(target_server, working_url)
            return

        self.target_remote_server = target_server
        self.target_remote_url = working_url
        self.current_mode = mode_transfert
        self.cart = []
        self.selected_entity = {'id': None, 'name': target_server.get('name', 'Magasin Distant')}
        self.selected_location = LOC_STORE
        self.is_remote_live_data = False

        t_name = target_server.get('name', '')
        title_map = {
            'remote_transfer_out': f'Envoyer stock -> {t_name}',
            'remote_transfer_in': f'Recevoir stock <- {t_name}',
            'remote_return_client': f'Retour entrant <- {t_name}',
            'remote_return_supplier': f'Retour sortant -> {t_name}',
        }
        self.prod_toolbar.title = self.fix_text(title_map.get(mode_transfert, 'Opération'))
        self.prod_toolbar.subtitle = self.fix_text(f'Magasin cible : {t_name}')
        self.prod_toolbar.md_bg_color = (0.4, 0.1, 0.8, 1)
        self.prod_toolbar.mode_icon = 'store-marker-outline'
        self.theme_cls.primary_palette = 'DeepPurple'
        self.cart_bar.md_bg_color = (0.4, 0.1, 0.8, 1)
        if self.btn_add_prod in self.prod_search_layout.children:
            self.prod_search_layout.remove_widget(self.btn_add_prod)
        if self.btn_scan_prod not in self.prod_search_layout.children:
            self.prod_search_layout.add_widget(self.btn_scan_prod)
        self.cart_bar.opacity = 1
        self.cart_bar.disabled = False
        self.cart_bar.height = dp(60)
        self.update_cart_button()
        self.prepare_products_for_rv([])

        def _switch(dt):
            self.sm.current = 'products'
            self.notify(f'Connexion à {t_name}...', 'info')
            self._fetch_remote_products_for_transfer(mode_transfert)

        Clock.schedule_once(_switch, 0.2)

    def _fetch_remote_products_for_transfer(self, mode_transfert: str):
        import concurrent.futures

        self._remote_fetch_seq = getattr(self, '_remote_fetch_seq', 0) + 1
        seq = self._remote_fetch_seq

        remote_cache = load_safe_store(self.user_data_dir, 'remote_stores_cache.json')
        target_name = self.target_remote_server.get('name', 'Inconnu')
        cache_key = f"store_{target_name.replace(' ', '_')}"
        base_url = self.target_remote_url.split('/api/')[0]
        remote_headers = ApiClient.build_headers(pin=self.target_remote_server.get('pin', ''))
        local_base_url = self.api_base
        local_headers = ApiClient.build_headers()
        encoded_user = urllib.parse.quote(self.current_user_name)
        encoded_mode = urllib.parse.quote(str(mode_transfert or ''))

        cached_local = []
        if self.all_products_truck:
            cached_local = list(self.all_products_truck)
        elif self.cache_store and self.cache_store.exists('products'):
            cached_local = self._unwrap_product_list(self.cache_store.get('products').get('data', []))
        else:
            cached_local = list(self.all_products_raw or [])

        def _match_catalogs(local_prods: list, target_prods: list):
            target_bc_map = {
                str(p.get('barcode', '')).strip(): p
                for p in (target_prods or [])
                if str(p.get('barcode', '')).strip()
            }
            filtered_out, filtered_in = [], []
            for lp in local_prods or []:
                bc = str(lp.get('barcode', '')).strip()
                if bc and bc in target_bc_map:
                    rp = target_bc_map[bc]
                    m_out = lp.copy()
                    m_out['barcode'] = bc
                    filtered_out.append(m_out)

                    m_in = lp.copy()
                    m_in['barcode'] = bc
                    m_in['stock'] = rp.get('stock', 0)
                    m_in['stock_store'] = rp.get('stock_store', rp.get('stock', 0))
                    m_in['stock_warehouse'] = rp.get('stock_warehouse', 0)
                    filtered_in.append(m_in)
            return filtered_out, filtered_in

        @mainthread
        def _apply_to_ui(filtered_out, filtered_in, is_from_cache: bool, fresh_local=None, fresh_remote=None):
            if seq != getattr(self, '_remote_fetch_seq', 0) or self.current_mode != mode_transfert:
                return
            if fresh_local:
                self.all_products_truck = list(fresh_local)
                self.all_products_raw = list(fresh_local)
                if self.cache_store:
                    self.cache_store.put('products', data=list(fresh_local))
            if fresh_remote:
                remote_cache.put(cache_key, products=list(fresh_remote), timestamp=time.time())

            self.remote_filtered_products_out = filtered_out
            self.remote_filtered_products_in = filtered_in
            final_list = filtered_in if mode_transfert in ('remote_transfer_in', 'remote_return_client') else filtered_out

            if not final_list and not is_from_cache:
                self.notify('Aucun produit commun avec Code-Barres trouvé.', 'error')
            elif is_from_cache:
                self.notify(f'{len(final_list)} produits compatibles (cache).', 'warning')
            else:
                self.is_remote_live_data = True
                self.notify(f'{len(final_list)} produits synchronisés.', 'success')
            self.prepare_products_for_rv(final_list)

        cached_remote_used = False
        if remote_cache.exists(cache_key):
            cached_prods = remote_cache.get(cache_key).get('products', [])
            if cached_prods and cached_local:
                cached_remote_used = True
                c_out, c_in = _match_catalogs(cached_local, cached_prods)
                _apply_to_ui(c_out, c_in, is_from_cache=True)

        def _fetch_all_pages(url_prefix: str, hdrs: dict, extra_query: str = '') -> list:
            items = []
            seen_ids = set()
            offset = 0
            page_limit = 200
            while seq == getattr(self, '_remote_fetch_seq', 0):
                url = f'{url_prefix}/api/products?offset={offset}&limit={page_limit}{extra_query}'
                res = requests.get(url, headers=hdrs, timeout=12, verify=False)
                if res.status_code != 200:
                    return [] if offset == 0 else items
                payload = res.json()
                total_server = int(payload.get('total', 0) or 0) if isinstance(payload, dict) else 0
                batch = self._unwrap_product_list(payload)
                if not batch:
                    break
                for p in batch:
                    pid = str(p.get('id', ''))
                    if pid not in seen_ids:
                        seen_ids.add(pid)
                        items.append(p)
                offset += len(batch)
                if len(batch) < page_limit or (total_server > 0 and offset >= total_server):
                    break
            return items

        def _worker():
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
                    fut_loc = ex.submit(_fetch_all_pages, local_base_url, local_headers, f'&username={encoded_user}&mode={encoded_mode}')
                    fut_rem = ex.submit(_fetch_all_pages, base_url, remote_headers, '')
                    live_local = fut_loc.result()
                    live_remote = fut_rem.result()

                if seq != getattr(self, '_remote_fetch_seq', 0):
                    return
                effective_local = live_local if live_local else cached_local
                if live_remote and effective_local:
                    f_out, f_in = _match_catalogs(effective_local, live_remote)
                    _apply_to_ui(
                        f_out,
                        f_in,
                        is_from_cache=False,
                        fresh_local=live_local or None,
                        fresh_remote=live_remote,
                    )
                elif not cached_remote_used:
                    Clock.schedule_once(
                        lambda dt: self.notify('Impossible de récupérer les produits du magasin cible.', 'error')
                        if seq == getattr(self, '_remote_fetch_seq', 0) and self.current_mode == mode_transfert
                        else None,
                        0,
                    )
            except Exception:
                if not cached_remote_used:
                    Clock.schedule_once(
                        lambda dt: self.notify('Erreur de synchronisation des catalogues.', 'error')
                        if seq == getattr(self, '_remote_fetch_seq', 0) and self.current_mode == mode_transfert
                        else None,
                        0,
                    )

        threading.Thread(target=_worker, daemon=True).start()

    def submit_remote_transfer(self, paid_amount=0.0, payment_method: str = ''):
        if self.is_transaction_in_progress:
            return
        if not self.cart:
            self.notify('Le panier est vide !', 'error')
            return
        if getattr(self, 'pay_dialog', None):
            self.pay_dialog.dismiss()
            self.pay_dialog = None
        self.is_transaction_in_progress = True

        remote_cache = load_safe_store(self.user_data_dir, 'remote_stores_cache.json')
        target_name = self.target_remote_server.get('name', 'Magasin Distant')
        c_key = f"store_{target_name.replace(' ', '_')}"
        remote_bc_map = {}
        if remote_cache.exists(c_key):
            for rp in remote_cache.get(c_key).get('products', []):
                bc = str(rp.get('barcode', '')).strip()
                if bc:
                    remote_bc_map[bc] = int(rp.get('id', 0))

        local_bc_map = {}
        local_src = self._unwrap_product_list(self.cache_store.get('products').get('data', [])) if self.cache_store.exists('products') else self.all_products_raw
        for lp in local_src:
            bc = str(lp.get('barcode', '')).strip()
            if bc:
                local_bc_map[bc] = int(lp.get('id', 0))

        validation_error = False
        bad_name, bad_reason = '', ''

        def _build_items(source_cart: list, is_remote: bool) -> list:
            nonlocal validation_error, bad_name, bad_reason
            bc_map = remote_bc_map if is_remote else local_bc_map
            out = []
            for item in source_cart:
                item_bc = str(item.get('barcode', '')).strip()
                if not item_bc:
                    match = next((p for p in self.all_products_raw if str(p.get('id')) == str(item.get('id'))), None)
                    item_bc = str(match.get('barcode', '')).strip() if match else ''
                if not item_bc:
                    validation_error = True
                    bad_name = str(item.get('name', 'Article'))
                    bad_reason = 'Produit sans Code-Barres.'
                    return []
                if item_bc not in bc_map:
                    validation_error = True
                    bad_name = str(item.get('name', 'Article'))
                    bad_reason = f'Code-Barres ({item_bc}) introuvable dans le catalogue cible.'
                    return []
                out.append({
                    'id': bc_map[item_bc],
                    'barcode': item_bc,
                    'qty': float(FinancialEngine.quantize_qty(item.get('qty', 0))),
                    'price': round(float(item.get('price', 0) or 0), 6) if item.get('is_special_price') else float(FinancialEngine.quantize_money(item.get('price', 0))),
                    'tva': float(FinancialEngine.to_decimal(item.get('tva', 0))),
                    'name': str(item.get('name', '')),
                    'is_special_price': bool(item.get('is_special_price', False)),
                })
            return out

        local_name = 'Magasin Local'
        if self.store.exists('servers_config'):
            cfg = self.store.get('servers_config')
            srvs = cfg.get('list', [])
            a_idx = cfg.get('active_index', 0)
            if a_idx < len(srvs):
                local_name = srvs[a_idx].get('name', 'Magasin Local')

        print_on_srv = self.store.get('printer_config').get('auto_server', False) if self.store.exists('printer_config') else False
        creation_ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        paid_dec = FinancialEngine.quantize_money(paid_amount)

        def _pair_id():
            return f'[ID:TR-{int(time.time())}-{random.randint(1000, 9999)}]'

        def _build_payload(doc_type, notes, items, entity_name, loc=LOC_STORE):
            ht, _ = FinancialEngine.calculate_cart_totals(items, False)
            if doc_type == DOC_BS:
                final_paid = Decimal('0.00')
                final_method = ''
            else:
                final_paid = paid_dec
                final_method = payment_method or ServerProtocol.PAY_CASH
            return {
                'doc_type': doc_type,
                'items': items,
                'amount': float(ht),
                'user_name': self.current_user_name,
                'timestamp': creation_ts,
                'payment_info': {
                    'amount': float(final_paid),
                    'total': float(ht),
                    'method': final_method,
                    'timbre': 0.0,
                },
                'notes': notes,
                'entity': entity_name,
                'entity_name': entity_name,
                'location': loc,
                'purchase_location': loc,
                'is_transfer': True,
                'print_on_server': print_on_srv,
            }

        local_payloads, remote_payloads = [], []
        if self.current_mode == 'remote_transfer_out':
            il, ir = _build_items(self.cart, False), _build_items(self.cart, True)
            if not validation_error:
                pid = _pair_id()
                local_payloads.append(_build_payload(DOC_BS, f'Envoi vers: {target_name} {pid}', il, target_name, self.selected_location))
                remote_payloads.append(_build_payload(DOC_BA, f'Réception auto depuis: {local_name} {pid}', ir, local_name, LOC_STORE))
        elif self.current_mode == 'remote_transfer_in':
            il, ir = _build_items(self.cart, False), _build_items(self.cart, True)
            if not validation_error:
                pid = _pair_id()
                local_payloads.append(_build_payload(DOC_BA, f'Réception depuis: {target_name} {pid}', il, target_name, self.selected_location))
                remote_payloads.append(_build_payload(DOC_BS, f'Envoi auto vers: {local_name} {pid}', ir, local_name, LOC_STORE))
        elif self.current_mode == 'remote_return_client':
            il, ir = _build_items(self.cart, False), _build_items(self.cart, True)
            if not validation_error:
                pid = _pair_id()
                local_payloads.append(_build_payload(DOC_RC, f'Retour Client de: {target_name} {pid}', il, target_name, self.selected_location))
                remote_payloads.append(_build_payload(DOC_RF, f'Retour Fourn. auto vers: {local_name} {pid}', ir, local_name, LOC_STORE))
        elif self.current_mode == 'remote_return_supplier':
            il, ir = _build_items(self.cart, False), _build_items(self.cart, True)
            if not validation_error:
                pid = _pair_id()
                local_payloads.append(_build_payload(DOC_RF, f'Retour Fournisseur vers: {target_name} {pid}', il, target_name, self.selected_location))
                remote_payloads.append(_build_payload(DOC_RC, f'Retour Client auto depuis: {local_name} {pid}', ir, local_name, LOC_STORE))

        if validation_error:
            self.is_transaction_in_progress = False
            self.show_server_error_dialog(
                'Opération bloquée',
                f'Le produit :\n[b]{bad_name}[/b]\n\n{bad_reason}\n\nAssurez-vous que le Code-Barres est identique dans les deux magasins.',
            )
            return

        remote_headers = ApiClient.build_headers(pin=self.target_remote_server.get('pin', ''))
        local_headers = ApiClient.build_headers()
        self.sync_engine_state = {'reqs': [], 'current_index': 0}
        for lp in local_payloads:
            self.sync_engine_state['reqs'].append({'type': 'local', 'url': f'{self.api_base}/api/submit_order', 'payload': lp, 'headers': local_headers, 'server_id': None, 'doc_type': lp['doc_type']})
        for rp in remote_payloads:
            self.sync_engine_state['reqs'].append({'type': 'remote', 'url': self.target_remote_url, 'payload': rp, 'headers': remote_headers, 'server_id': None, 'doc_type': rp['doc_type']})
        self.open_multi_sync_modal()

    def open_multi_sync_modal(self):
        self.sync_modal = ModalView(size_hint=(0.88, None), height=dp(290), auto_dismiss=False, background_color=(0, 0, 0, 0.7))
        self.sync_modal_card = MDCard(orientation='vertical', padding=dp(20), spacing=dp(16), radius=[18], md_bg_color=(1, 1, 1, 1), elevation=2)
        self.sync_modal_title = MDLabel(text='Synchronisation en cours...', halign='center', font_style='H6', bold=True, theme_text_color='Primary', size_hint_y=None, height=dp(30))
        self.sync_modal_card.add_widget(self.sync_modal_title)

        self.sync_center_box = MDFloatLayout(size_hint_y=None, height=dp(96))
        self.sync_spinner = MDSpinner(size_hint=(None, None), size=(dp(56), dp(56)), pos_hint={'center_x': 0.5, 'center_y': 0.5}, active=True, palette=[[0.09, 0.44, 0.84, 1]])
        self.sync_icon = MDIcon(icon='check-circle', font_size='74sp', pos_hint={'center_x': 0.5, 'center_y': 0.5}, theme_text_color='Custom', text_color=(0.04, 0.62, 0.25, 1), opacity=0)
        self.sync_center_box.add_widget(self.sync_spinner)
        self.sync_center_box.add_widget(self.sync_icon)
        self.sync_modal_card.add_widget(self.sync_center_box)

        self.sync_status_label = MDLabel(text='Préparation...', halign='center', font_style='Body2', theme_text_color='Secondary', size_hint_y=None, height=dp(36))
        self.sync_modal_card.add_widget(self.sync_status_label)

        self.sync_btn_box = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint_y=None, height=0, opacity=0)
        self.sync_btn_cancel = self._ui_card_btn('ANNULER', (0.92, 0.93, 0.95, 1), text_color=(0.82, 0.12, 0.12, 1), size_hint_x=0.5, height=46, on_release=self._on_sync_cancel_clicked)
        self.sync_btn_retry = self._ui_card_btn('RÉESSAYER', (0.09, 0.44, 0.84, 1), icon='refresh', size_hint_x=0.5, height=46, elevation=1, on_release=self._on_sync_retry_clicked)
        self.sync_btn_box.add_widget(self.sync_btn_cancel)
        self.sync_btn_box.add_widget(self.sync_btn_retry)
        self.sync_modal_card.add_widget(self.sync_btn_box)

        self.sync_modal.add_widget(self.sync_modal_card)
        self.sync_modal.open()
        Clock.schedule_once(lambda dt: self._process_next_sync_request(), 0.4)

    def _process_next_sync_request(self):
        if not hasattr(self, 'sync_engine_state') or not getattr(self, 'sync_modal', None):
            return
        reqs = self.sync_engine_state['reqs']
        idx = self.sync_engine_state['current_index']

        if idx >= len(reqs):
            self.sync_spinner.active = False
            self.sync_spinner.opacity = 0
            self.sync_icon.icon = 'check-circle'
            self.sync_icon.text_color = (0.04, 0.62, 0.25, 1)
            Animation(opacity=1, font_size=dp(80), d=0.4, t='out_back').start(self.sync_icon)
            self.sync_modal_title.text = ''
            self.sync_modal_title.height = 0

            total_sent = sum(len(r['payload'].get('items', [])) for r in reqs if r['type'] == 'remote')
            total_recv = sum(int(r.get('server_saved_count', 0)) for r in reqs if r['type'] == 'remote')
            total_qty = sum(FinancialEngine.to_decimal(i.get('qty', 0)) for r in reqs if r['type'] == 'remote' for i in r['payload'].get('items', []))
            target_name = getattr(self, 'target_remote_server', {}).get('name', 'Magasin Distant')

            self.sync_status_label.markup = True
            self.sync_status_label.halign = 'center'
            self.sync_status_label.text = (
                f'[color=#009933][size=18sp][b]Opération Réussie (100%)[/b][/size][/color]\n\n'
                f'[color=#34495E][b]Destination :[/b] {target_name}[/color]\n'
                f'[color=#2980B9][b]Articles envoyés :[/b] {total_sent} produit(s)[/color]\n'
                f'[color=#27AE60][b]Articles reçus :[/b] {total_recv} produit(s)[/color]\n'
                f'[color=#E67E22][b]Quantité totale :[/b] {FinancialEngine.format_qty(total_qty)}[/color]'
            )
            self.sync_status_label.height = dp(150)
            self.sync_modal_card.height = dp(350)
            self.sync_modal.height = dp(350)

            def _finish(inst):
                if getattr(self, 'sync_modal', None):
                    self.sync_modal.dismiss()
                self.is_transaction_in_progress = False
                self.notify(f'Transfert exact : {total_sent} article(s)', 'success')
                self.cart = []
                self.update_cart_button()
                self.go_back()

            self.sync_btn_box.clear_widgets()
            self.sync_btn_box.add_widget(self._ui_card_btn("TERMINER L'OPÉRATION", (0.04, 0.62, 0.25, 1), icon='check-circle-outline', height=48, elevation=1, on_release=_finish))
            self.sync_btn_box.height = dp(52)
            self.sync_btn_box.opacity = 1
            return

        cur_req = reqs[idx]
        target_str = 'votre magasin' if cur_req['type'] == 'local' else 'le magasin distant'
        step_cnt = len(cur_req['payload'].get('items', []))
        self.sync_spinner.active = True
        self.sync_spinner.opacity = 1
        self.sync_icon.opacity = 0
        self.sync_modal_title.text = f'Étape {idx + 1}/{len(reqs)}'
        self.sync_status_label.markup = False
        self.sync_status_label.text = f'Envoi de {step_cnt} article(s) vers {target_str}...\nVeuillez patienter.'

        def _worker():
            try:
                res = requests.post(
                    cur_req['url'],
                    data=json.dumps(cur_req['payload']),
                    headers=cur_req['headers'],
                    timeout=(10.0, 45.0),
                    verify=False,
                    allow_redirects=False,
                )
                if res.status_code in (200, 201):
                    result = res.json()
                    if result.get('status') == 'success':
                        if 'saved_count' in result and int(result['saved_count']) != step_cnt:
                            Clock.schedule_once(lambda dt: _fail('Réception incomplète sur le serveur cible. Veuillez réessayer.'), 0)
                            return
                        Clock.schedule_once(lambda dt: _ok(result), 0)
                    else:
                        Clock.schedule_once(lambda dt: _fail(ServerProtocol.translate_server_error_fr(result.get('message', 'Opération refusée.'))), 0)
                else:
                    try:
                        err_json = res.json()
                        msg = ServerProtocol.translate_server_error_fr(err_json.get('message', f'Erreur HTTP {res.status_code}'))
                    except Exception:
                        msg = f'Erreur serveur ({res.status_code}).'
                    Clock.schedule_once(lambda dt: _fail(msg), 0)
            except requests.exceptions.Timeout:
                Clock.schedule_once(lambda dt: _fail("Délai d'attente dépassé. Vérifiez la connexion."), 0)
            except Exception:
                Clock.schedule_once(lambda dt: _fail('Impossible de contacter le magasin cible.'), 0)

        def _ok(result: dict):
            cur_req['server_id'] = result.get('server_id')
            cur_req['server_saved_count'] = result.get('saved_count', 0)
            cur_req['invoice_number'] = result.get('invoice_number', '')
            p_copy = cur_req['payload'].copy()
            p_copy['invoice_number'] = cur_req['invoice_number']
            p_dt = str(p_copy.get('doc_type', '')).strip().upper()
            if p_dt not in (DOC_FC, DOC_FP, DOC_FF, DOC_DP, DOC_BI, DOC_BE, DOC_BS, DOC_DS) and self.store.exists('printer_config'):
                conf = self.store.get('printer_config')
                if conf.get('auto', False) and conf.get('mac', ''):
                    if getattr(self, '_print_lock', None) is None:
                        self._print_lock = threading.Lock()
                    smart_dur = max(4.5, 4.0 + len(p_copy.get('items') or []) * 0.65)
                    self._print_cooldown_until = max(getattr(self, '_print_cooldown_until', 0.0), time.monotonic() + smart_dur)
                    threading.Thread(target=self.print_ticket_bluetooth, args=(p_copy,), daemon=True).start()
            self.sync_engine_state['current_index'] += 1
            self._process_next_sync_request()

        def _fail(msg: str):
            self.sync_spinner.active = False
            self.sync_spinner.opacity = 0
            self.sync_icon.icon = 'close-circle'
            self.sync_icon.text_color = (0.85, 0.12, 0.12, 1)
            self.sync_icon.font_size = dp(72)
            self.sync_icon.opacity = 1
            self.sync_modal_title.text = ''
            self.sync_modal_title.height = 0
            self.sync_status_label.markup = True
            self.sync_status_label.text = f'[color=#C0392B][size=18sp][b]Échec du Transfert[/b][/size][/color]\n\n[color=#34495E][b]{msg}[/b][/color]'
            self.sync_status_label.height = dp(125)
            self.sync_modal_card.height = dp(325)
            self.sync_modal.height = dp(325)
            self.sync_btn_box.height = dp(50)
            self.sync_btn_box.opacity = 1
            self.sync_btn_cancel.disabled = False
            self.sync_btn_retry.disabled = False

        threading.Thread(target=_worker, daemon=True).start()

    def _on_sync_retry_clicked(self, instance):
        self.sync_btn_retry.disabled = True
        self.sync_btn_cancel.disabled = True
        self.sync_btn_box.height = 0
        self.sync_btn_box.opacity = 0
        self.sync_spinner.active = True
        self.sync_spinner.opacity = 1
        self.sync_icon.opacity = 0
        self.sync_modal_title.text = 'Nouvelle tentative...'
        self.sync_modal_title.height = dp(30)
        self.sync_status_label.markup = False
        self.sync_status_label.height = dp(36)
        self.sync_modal_card.height = dp(290)
        self.sync_modal.height = dp(290)
        self.sync_status_label.text = 'Renvoi des données...'
        Clock.schedule_once(lambda dt: self._process_next_sync_request(), 0.4)

    def _on_sync_cancel_clicked(self, instance):
        self.sync_btn_cancel.disabled = True
        self.sync_btn_retry.disabled = True
        self.sync_modal_title.text = 'Annulation sécurisée...'
        self.sync_modal_title.height = dp(30)
        self.sync_status_label.markup = False
        self.sync_status_label.height = dp(42)
        self.sync_status_label.text = "Suppression des documents partiels. Ne quittez pas l'application."
        self.sync_spinner.active = True
        self.sync_spinner.opacity = 1
        self.sync_icon.opacity = 0

        reqs = getattr(self, 'sync_engine_state', {}).get('reqs', [])
        completed = [r for r in reqs if r.get('server_id') is not None]
        if not completed:
            self._finish_rollback([], [])
            return

        def _rollback():
            ok_list, fail_list = [], []
            for r in completed:
                inv_num = r.get('invoice_number') or r.get('doc_type', 'Doc')
                try:
                    base_url = r['url'].split('/api/')[0]
                    res = requests.post(
                        f'{base_url}/api/delete_transaction',
                        json={'server_id': r['server_id'], 'is_transfer': r['doc_type'] == DOC_TR},
                        headers=r['headers'],
                        timeout=15.0,
                        verify=False,
                    )
                    if res.status_code == 200 and res.json().get('status') == 'success':
                        ok_list.append(inv_num)
                        r['server_id'] = None
                    else:
                        fail_list.append(inv_num)
                except Exception:
                    fail_list.append(inv_num)
            Clock.schedule_once(lambda dt: self._finish_rollback(ok_list, fail_list), 0)

        threading.Thread(target=_rollback, daemon=True).start()

    def _finish_rollback(self, ok_list: list, fail_list: list):
        if getattr(self, 'sync_modal', None):
            self.sync_modal.dismiss()
        self.is_transaction_in_progress = False
        if fail_list:
            self.notify(f'Annulation partielle ({len(fail_list)} erreur(s)).', 'error')
            failed_str = '\n'.join(f'- {d}' for d in fail_list)
            self.show_server_error_dialog(
                'Attention (Action requise)',
                f"Certains documents n'ont pas pu être supprimés automatiquement :\n\n[b]{failed_str}[/b]\n\nVeuillez les supprimer manuellement depuis l'historique.",
            )
        else:
            self.notify('Opération complètement annulée.', 'warning')

    def fetch_and_show_remote_stock(self, target_server: dict, working_url: str):
        loading_content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, height=dp(96), padding=dp(12))
        loading_content.add_widget(MDSpinner(size_hint=(None, None), size=(dp(34), dp(34)), pos_hint={'center_x': 0.5}))
        loading_content.add_widget(MDLabel(text='Téléchargement du catalogue...', halign='center', font_style='Body2', bold=True))
        self.stock_loading_dialog = MDDialog(title=f"Connexion : {target_server.get('name')}", type='custom', content_cls=loading_content, auto_dismiss=False, radius=[18, 18, 18, 18])
        self.stock_loading_dialog.open()

        def _worker():
            base_url = working_url.split('/api/')[0]
            headers = ApiClient.build_headers(pin=target_server.get('pin', ''))
            all_items = []
            seen_ids = set()
            offset = 0
            page_limit = 200
            try:
                while True:
                    res = requests.get(f'{base_url}/api/products?offset={offset}&limit={page_limit}', headers=headers, timeout=15, verify=False)
                    if res.status_code != 200:
                        if offset == 0:
                            Clock.schedule_once(lambda dt, sc=res.status_code: self._fail_remote_stock(f'Erreur serveur ({sc})'), 0)
                            return
                        break
                    payload = res.json()
                    total_server = int(payload.get('total', 0) or 0) if isinstance(payload, dict) else 0
                    batch = self._unwrap_product_list(payload)
                    if not batch:
                        break
                    for p in batch:
                        pid = str(p.get('id', ''))
                        if pid not in seen_ids:
                            seen_ids.add(pid)
                            all_items.append(p)
                    offset += len(batch)
                    if len(batch) < page_limit or (total_server > 0 and offset >= total_server):
                        break
                self.temp_remote_stock_list = all_items
                Clock.schedule_once(lambda dt: self._show_remote_stock_ui(target_server.get('name')), 0)
            except Exception as exc:
                Clock.schedule_once(lambda dt, e=exc: self._fail_remote_stock(f'Erreur connexion : {e}'), 0)

        threading.Thread(target=_worker, daemon=True).start()

    def _fail_remote_stock(self, msg: str):
        if getattr(self, 'stock_loading_dialog', None):
            self.stock_loading_dialog.dismiss()
        self.notify(msg, 'error')

    def _show_remote_stock_ui(self, store_name: str):
        if getattr(self, 'stock_loading_dialog', None):
            self.stock_loading_dialog.dismiss()
        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, height=min(dp(595), Window.height * 0.82), padding=[0, dp(2), 0, 0])
        search_row = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint_y=None, height=dp(50))
        search_card = MDCard(
            orientation='horizontal',
            size_hint_x=1,
            radius=[12],
            elevation=0,
            md_bg_color=(0.95, 0.96, 0.98, 1),
            line_color=(0.86, 0.88, 0.93, 1),
            line_width=1,
            padding=[dp(12), 0, dp(8), 0],
        )
        self.remote_stock_search = SmartTextField(
            hint_text='Rechercher un produit...',
            mode='line',
            line_color_normal=(0, 0, 0, 0),
            line_color_focus=(0, 0, 0, 0),
            icon_right='magnify',
            pos_hint={'center_y': 0.5},
        )
        search_card.add_widget(self.remote_stock_search)
        self.btn_sort_remote = self._ui_icon_pill(
            'sort-alphabetical-variant',
            (0.94, 0.95, 0.97, 1),
            (0.2, 0.2, 0.25, 1),
            on_release=self._toggle_remote_stock_sort,
            size_dp=48,
            radius=12,
            icon_size='22sp',
            border_color=(0.86, 0.88, 0.93, 1),
        )
        search_row.add_widget(search_card)
        search_row.add_widget(self.btn_sort_remote)
        content.add_widget(search_row)

        self.remote_stock_rv = RemoteStockRV(self)
        self.remote_stock_rv.size_hint_y = 1
        content.add_widget(self.remote_stock_rv)
        content.add_widget(self._ui_card_btn('FERMER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), height=46, on_release=lambda x: self.remote_stock_dialog.dismiss()))

        self.remote_stock_search.bind(text=lambda inst, txt: self.filter_remote_stock_list(inst.get_value() if hasattr(inst, 'get_value') else txt))

        self.remote_stock_sort_mode = 'name'
        self.remote_stock_offset = 0
        self.remote_stock_loading_lock = False
        self._filtered_remote_stock_source = []
        self.remote_stock_dialog = MDDialog(
            title=self.fix_text(f'Stock : {store_name}'),
            type='custom',
            content_cls=content,
            size_hint=(0.96, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.remote_stock_dialog)
        self.remote_stock_dialog.open()
        self.filter_remote_stock_list('')

    def filter_remote_stock_list(self, query: str):
        if not hasattr(self, 'temp_remote_stock_list') or not hasattr(self, 'remote_stock_rv'):
            return
        q_low = str(query or '').lower().strip()
        filtered = [
            p for p in self.temp_remote_stock_list
            if not ServerProtocol.is_default_product(p)
            and (not q_low or q_low in str(p.get('name', '')).lower() or q_low in str(p.get('barcode', '')).lower())
        ]
        if getattr(self, 'remote_stock_sort_mode', 'name') == 'qty':
            filtered.sort(
                key=lambda x: (
                    FinancialEngine.to_decimal(x.get('stock_store', x.get('stock', 0)))
                    + FinancialEngine.to_decimal(x.get('stock_warehouse', 0))
                )
            )
        else:
            filtered.sort(key=lambda x: str(x.get('name', '')).lower())
        self._filtered_remote_stock_source = filtered
        self.remote_stock_offset = 0
        self.remote_stock_loading_lock = False
        self.remote_stock_rv.data = []
        self.remote_stock_rv.scroll_y = 1.0
        self._load_more_remote_stock()

    def _toggle_remote_stock_sort(self, instance):
        if getattr(self, 'remote_stock_sort_mode', 'name') == 'name':
            self.remote_stock_sort_mode = 'qty'
            instance._ico.icon = 'sort-numeric-ascending'
            instance.md_bg_color = (0.8, 0.9, 1, 1)
            self.notify('Tri : Quantité croissante', 'info')
        else:
            self.remote_stock_sort_mode = 'name'
            instance._ico.icon = 'sort-alphabetical-variant'
            instance.md_bg_color = (0.94, 0.95, 0.97, 1)
            self.notify('Tri : Alphabétique (A-Z)', 'info')
        q = self.remote_stock_search.get_value() if hasattr(self, 'remote_stock_search') else ''
        self.filter_remote_stock_list(q)

    def _load_more_remote_stock(self):
        if getattr(self, 'remote_stock_loading_lock', False):
            return
        src = getattr(self, '_filtered_remote_stock_source', [])
        offset = getattr(self, 'remote_stock_offset', 0)
        if offset >= len(src):
            return
        self.remote_stock_loading_lock = True
        is_reset = offset == 0
        end_idx = min(offset + 50, len(src))
        batch = src[offset:end_idx]

        def _worker():
            rv_data = []
            for p in batch:
                s_store = FinancialEngine.to_decimal(p.get('stock_store', p.get('stock', 0)))
                s_wh = FinancialEngine.to_decimal(p.get('stock_warehouse', 0))
                if s_store <= UNLIMITED_STOCK_THRESHOLD or s_wh <= UNLIMITED_STOCK_THRESHOLD:
                    qty_str, q_col = 'Illimité', [0.08, 0.42, 0.78, 1]
                else:
                    total_stock = s_store + s_wh
                    qty_str = FinancialEngine.format_qty(total_stock)
                    q_col = [0.04, 0.58, 0.22, 1] if total_stock > 0 else [0.82, 0.12, 0.12, 1]
                rv_data.append({'name_str': self.fix_text(p.get('name', '')), 'qty_str': qty_str, 'qty_color': q_col})
            Clock.schedule_once(lambda dt: _append(rv_data, end_idx), 0)

        def _append(new_data, new_offset):
            if hasattr(self, 'remote_stock_rv') and self.remote_stock_rv and getattr(self, 'remote_stock_dialog', None) and self.remote_stock_dialog.parent:
                self.remote_stock_offset = new_offset
                self._preserve_rv_scroll_on_append(self.remote_stock_rv, new_data, reset=is_reset)
            self.remote_stock_loading_lock = False

        threading.Thread(target=_worker, daemon=True).start()

    def show_split_history_dialog(self, target_server: dict, working_url: str):
        from kivy.uix.recycleboxlayout import RecycleBoxLayout

        if getattr(self, 'split_hist_dialog', None):
            self.split_hist_dialog.dismiss()
        self._split_target_server = target_server
        self._split_working_url = working_url
        self.local_name = 'Magasin Local'
        if self.store.exists('servers_config'):
            cfg = self.store.get('servers_config')
            srvs = cfg.get('list', [])
            if cfg.get('active_index', 0) < len(srvs):
                self.local_name = srvs[cfg.get('active_index', 0)].get('name', 'Magasin Local')
        self.local_pin = self.store.get('config').get('server_pin', '') if self.store.exists('config') else ''
        self.remote_name = target_server.get('name', 'Magasin Distant')
        self.remote_pin = target_server.get('pin', '')

        self.split_list_source = []
        self.split_page_offset = 0
        self.is_loading_more_split = False
        self.split_batch_size = 15

        class _SplitHistoryRow(RecycleDataViewBehavior, MDBoxLayout):
            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                self.orientation = 'horizontal'
                self.size_hint_y = None
                self.height = dp(115)
                self.spacing = dp(6)
                self._left_info = None
                self._right_info = None
                self.left_widgets = self._build_side_card('left')
                self.right_widgets = self._build_side_card('right')
                self.add_widget(self.left_widgets['card'])
                self.add_widget(self.right_widgets['card'])

            def _build_side_card(self, side_key: str) -> dict:
                card = MDCard(
                    orientation='vertical',
                    size_hint_y=None,
                    height=dp(115),
                    radius=[12],
                    elevation=0,
                    ripple_behavior=True,
                    md_bg_color=(1, 1, 1, 1),
                    line_color=(0.88, 0.90, 0.94, 1),
                    line_width=1,
                    on_release=lambda *a, k=side_key: self._on_side_tap(k),
                )
                root_fl = MDFloatLayout()

                doc_box = MDBoxLayout(
                    orientation='vertical',
                    size_hint=(1, 1),
                    pos_hint={'x': 0, 'y': 0},
                    padding=[dp(5), dp(10), dp(5), dp(8)],
                )
                lbl_doc = MDLabel(
                    text='',
                    bold=True,
                    font_style='Subtitle2',
                    halign='center',
                    theme_text_color='Custom',
                    size_hint_y=None,
                    height=dp(20),
                )
                lbl_ref = MDLabel(
                    text='',
                    font_style='Caption',
                    halign='center',
                    theme_text_color='Custom',
                    text_color=(0.48, 0.50, 0.56, 1),
                    size_hint_y=None,
                    height=dp(15),
                    shorten=True,
                )
                lbl_amt = MDLabel(
                    text='',
                    bold=True,
                    font_style='Subtitle1',
                    halign='center',
                    theme_text_color='Custom',
                    text_color=(0.1, 0.12, 0.16, 1),
                    size_hint_y=None,
                    height=dp(25),
                    max_lines=1,
                )
                d_box = MDCard(
                    size_hint=(None, None),
                    size=(dp(112), dp(20)),
                    md_bg_color=(0, 0, 0, 0.06),
                    radius=[4],
                    elevation=0,
                    pos_hint={'center_x': 0.5},
                )
                lbl_time = MDLabel(
                    text='',
                    font_style='Caption',
                    bold=True,
                    halign='center',
                    theme_text_color='Custom',
                    text_color=(0.28, 0.30, 0.34, 1),
                )
                d_box.add_widget(lbl_time)

                doc_box.add_widget(lbl_doc)
                doc_box.add_widget(lbl_ref)
                doc_box.add_widget(lbl_amt)
                doc_box.add_widget(MDBoxLayout(size_hint_y=1))
                doc_box.add_widget(d_box)

                missing_box = MDFloatLayout(size_hint=(1, 1), pos_hint={'x': 0, 'y': 0})
                missing_box.add_widget(
                    MDLabel(
                        text='Document manquant',
                        theme_text_color='Primary',
                        font_style='Caption',
                        bold=True,
                        halign='center',
                        pos_hint={'center_x': 0.5, 'center_y': 0.75},
                    )
                )
                missing_box.add_widget(
                    MDIcon(
                        icon='sync',
                        theme_text_color='Custom',
                        text_color=(0.09, 0.44, 0.84, 1),
                        font_size='34sp',
                        size_hint=(None, None),
                        size=(dp(36), dp(36)),
                        halign='center',
                        valign='middle',
                        pos_hint={'center_x': 0.5, 'center_y': 0.35},
                    )
                )

                verify_badge = MDCard(
                    size_hint=(None, None),
                    size=(dp(24), dp(24)),
                    radius=[12],
                    elevation=1,
                    md_bg_color=(1, 1, 1, 0.96),
                    line_color=(0.8, 0.8, 0.8, 0.5),
                    line_width=1,
                    pos_hint={'top': 0.95, 'right': 0.96},
                    opacity=0,
                )
                v_fl = MDFloatLayout()
                verify_ico = MDIcon(
                    icon='timer-sand',
                    theme_text_color='Custom',
                    text_color=(0.45, 0.50, 0.60, 1),
                    font_size='18sp',
                    size_hint=(None, None),
                    size=(dp(20), dp(20)),
                    halign='center',
                    valign='middle',
                    pos_hint={'center_x': 0.5, 'center_y': 0.5},
                )
                v_fl.add_widget(verify_ico)
                verify_badge.add_widget(v_fl)

                root_fl.add_widget(doc_box)
                root_fl.add_widget(missing_box)
                root_fl.add_widget(verify_badge)
                card.add_widget(root_fl)
                return {
                    'card': card,
                    'doc_box': doc_box,
                    'missing_box': missing_box,
                    'verify_badge': verify_badge,
                    'verify_ico': verify_ico,
                    'lbl_doc': lbl_doc,
                    'lbl_ref': lbl_ref,
                    'lbl_amt': lbl_amt,
                    'lbl_time': lbl_time,
                }

            def _apply_side(self, widgets: dict, info: dict | None):
                if not info:
                    widgets['card'].opacity = 0
                    widgets['card'].disabled = True
                    widgets['verify_badge'].opacity = 0
                    return
                widgets['card'].opacity = 1
                widgets['card'].disabled = False
                if info.get('is_missing'):
                    widgets['card'].md_bg_color = (1, 1, 1, 1)
                    widgets['card'].line_color = (0.88, 0.90, 0.94, 1)
                    widgets['doc_box'].opacity = 0
                    widgets['missing_box'].opacity = 1
                    widgets['verify_badge'].opacity = 0
                else:
                    txt_c = info['txt_color']
                    widgets['card'].md_bg_color = info['bg_color']
                    widgets['card'].line_color = (txt_c[0], txt_c[1], txt_c[2], 0.28)
                    widgets['lbl_doc'].text = info['lbl_doc']
                    widgets['lbl_doc'].text_color = txt_c
                    widgets['lbl_ref'].text = info['ref']
                    widgets['lbl_amt'].text = info['amt_text']
                    widgets['lbl_time'].text = info['time_str']
                    widgets['doc_box'].opacity = 1
                    widgets['missing_box'].opacity = 0

                    v_state = info.get('verify_state')
                    vb = widgets['verify_badge']
                    vi = widgets['verify_ico']
                    if v_state == 'match':
                        vb.opacity = 1
                        vb.md_bg_color = (1, 1, 1, 0.98)
                        vb.line_color = (0.04, 0.65, 0.26, 0.65)
                        vi.icon = 'check-circle'
                        vi.text_color = (0.04, 0.65, 0.26, 1)
                        vi.font_size = '20sp'
                    elif v_state == 'mismatch':
                        vb.opacity = 1
                        vb.md_bg_color = (1, 1, 1, 0.98)
                        vb.line_color = (0.86, 0.12, 0.14, 0.65)
                        vi.icon = 'close-circle'
                        vi.text_color = (0.86, 0.12, 0.14, 1)
                        vi.font_size = '20sp'
                    elif v_state == 'checking':
                        vb.opacity = 1
                        vb.md_bg_color = (1, 1, 1, 0.88)
                        vb.line_color = (0.72, 0.76, 0.84, 0.60)
                        vi.icon = 'timer-sand'
                        vi.text_color = (0.45, 0.50, 0.60, 1)
                        vi.font_size = '15sp'
                    elif v_state == 'error':
                        vb.opacity = 1
                        vb.md_bg_color = (1, 0.96, 0.88, 0.96)
                        vb.line_color = (0.88, 0.56, 0.08, 0.65)
                        vi.icon = 'alert-circle'
                        vi.text_color = (0.88, 0.48, 0.0, 1)
                        vi.font_size = '19sp'
                    else:
                        vb.opacity = 0

            def refresh_view_attrs(self, rv, index, data):
                self.index = index
                self._left_info = data.get('left_data')
                self._right_info = data.get('right_data')
                self._apply_side(self.left_widgets, self._left_info)
                self._apply_side(self.right_widgets, self._right_info)
                return super().refresh_view_attrs(rv, index, {})

            def _on_side_tap(self, side_key: str):
                info = self._left_info if side_key == 'left' else self._right_info
                if not info:
                    return
                app = MDApp.get_running_app()
                if not app:
                    return
                if info.get('is_missing'):
                    app._force_sync_missing_transfer(info['source_item'], info['is_missing_local'])
                else:
                    app.fetch_split_item_details(
                        info['item'],
                        info['is_local'],
                        info['remote_base'],
                        info['remote_pin'],
                        counterpart_item=info.get('counterpart_item'),
                    )

        class _SplitHistoryRV(_SmoothRecycleView):
            def __init__(self, app_ref, **kwargs):
                super().__init__(**kwargs)
                self.app_ref = app_ref

            def on_scroll_y(self, instance, value):
                if getattr(self, '_restoring_scroll', False):
                    return
                if value <= 0.15 and not self.loading_lock and len(self.data) >= 15:
                    if (
                        not getattr(self.app_ref, 'is_loading_more_split', False)
                        and getattr(self.app_ref, 'split_page_offset', 0) < len(getattr(self.app_ref, 'split_list_source', []))
                    ):
                        self.loading_lock = True
                        self.app_ref._load_more_split_history(reset=False)

        def _force_refresh_split(*_):
            if hasattr(self, '_split_verify_cache'):
                self._split_verify_cache.clear()
            if hasattr(self, '_split_items_cache'):
                self._split_items_cache.clear()
            self._trigger_split_fetch()

        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, height=min(dp(610), Window.height * 0.84), padding=[0, dp(2), 0, 0])
        header = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(38), spacing=dp(8))
        header.add_widget(MDLabel(text='Miroir des Transferts', font_style='H6', bold=True, theme_text_color='Primary', valign='center'))
        header.add_widget(self._ui_icon_pill('refresh', (0.90, 0.95, 1, 1), self.theme_cls.primary_color, on_release=_force_refresh_split, size_dp=36, icon_size='19sp'))
        content.add_widget(header)

        tabs_container, self.split_period_btns = self._ui_period_tabs(self._set_split_date_filter, self._open_split_date_picker)
        content.add_widget(tabs_container)

        split_header = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(36), spacing=dp(6))
        b_loc = MDCard(md_bg_color=(0.90, 0.95, 1, 1), line_color=(0.76, 0.86, 0.96, 1), line_width=1, radius=[10], elevation=0)
        b_loc.add_widget(MDLabel(text=self.fix_text(self.local_name), font_style='Caption', bold=True, halign='center', valign='middle', theme_text_color='Custom', text_color=(0.08, 0.35, 0.72, 1)))
        b_rem = MDCard(md_bg_color=(0.95, 0.91, 1, 1), line_color=(0.84, 0.76, 0.96, 1), line_width=1, radius=[10], elevation=0)
        b_rem.add_widget(MDLabel(text=self.fix_text(self.remote_name), font_style='Caption', bold=True, halign='center', valign='middle', theme_text_color='Custom', text_color=(0.45, 0.12, 0.68, 1)))
        split_header.add_widget(b_loc)
        split_header.add_widget(b_rem)
        content.add_widget(split_header)

        self.lbl_split_status = MDLabel(
            text='',
            halign='center',
            font_style='Caption',
            bold=True,
            theme_text_color='Hint',
            size_hint_y=None,
            height=0,
            opacity=0,
        )
        content.add_widget(self.lbl_split_status)

        self.rv_split_history = _SplitHistoryRV(self, size_hint=(1, 1))
        lm = RecycleBoxLayout(
            default_size=(None, dp(115)),
            default_size_hint=(1, None),
            size_hint_y=None,
            orientation='vertical',
            spacing=dp(8),
            padding=[dp(2), dp(4)],
        )
        lm.bind(minimum_height=lm.setter('height'))
        lm.viewclass = _SplitHistoryRow
        self.rv_split_history.add_widget(lm)
        self.rv_split_history.viewclass = _SplitHistoryRow
        content.add_widget(self.rv_split_history)

        content.add_widget(self._ui_card_btn('FERMER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), height=46, on_release=lambda x: self.split_hist_dialog.dismiss()))

        self.split_hist_dialog = MDDialog(
            title='',
            type='custom',
            content_cls=content,
            size_hint=(0.98, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.split_hist_dialog, top_pad=14, side_pad=12, bottom_pad=12, spacer_top=0)
        self.split_hist_dialog.open()
        self._set_split_date_filter('auj')

    def _open_split_date_picker(self, instance):
        dp_dlg = MDDatePicker(mode='range')
        dp_dlg.bind(on_save=lambda inst, val, dr: self._set_split_date_filter('custom', dr[0], dr[-1]) if dr else self._set_split_date_filter('custom', val, val))
        dp_dlg.open()

    def _set_split_date_filter(self, filter_type: str, start_date=None, end_date=None):
        today = datetime.now().date()
        cal_lbl = 'CAL'
        active_k = filter_type
        if filter_type == 'custom' and start_date and end_date:
            self._split_start_date, self._split_end_date = start_date, end_date
            cal_lbl = start_date.strftime('%d/%m') if start_date == end_date else 'CAL'
        elif filter_type == 'hier':
            self._split_start_date = self._split_end_date = today - timedelta(days=1)
        elif filter_type == 'semaine':
            self._split_start_date = today - timedelta(days=(today.weekday() + 2) % 7)
            self._split_end_date = today
        elif filter_type == 'mois':
            self._split_start_date = today.replace(day=1)
            self._split_end_date = today
        else:
            active_k = 'auj'
            self._split_start_date = self._split_end_date = today

        if getattr(self, 'split_period_btns', None):
            self._activate_period_tab(self.split_period_btns, active_k, cal_lbl)
        Clock.schedule_once(lambda dt: self._trigger_split_fetch(), 0.05)

    def _trigger_split_fetch(self):
        self._fetch_split_history(str(self._split_start_date), str(self._split_end_date))

    def _fetch_split_history(self, start_date_str: str, end_date_str: str):
        import concurrent.futures

        self._split_fetch_gen = getattr(self, '_split_fetch_gen', 0) + 1
        gen = self._split_fetch_gen
        if not hasattr(self, '_split_verify_cache'):
            self._split_verify_cache = {}
        if not hasattr(self, '_split_items_cache'):
            self._split_items_cache = {}
        if len(self._split_verify_cache) > 400:
            self._split_verify_cache.clear()
        if len(self._split_items_cache) > 600:
            self._split_items_cache.clear()

        self.split_list_source = []
        self.split_page_offset = 0
        self.is_loading_more_split = False
        self.split_batch_size = 15

        if getattr(self, 'lbl_split_status', None):
            self.lbl_split_status.text = f'Recherche du {start_date_str} au {end_date_str}...'
            self.lbl_split_status.height = dp(26)
            self.lbl_split_status.opacity = 1
        if getattr(self, 'rv_split_history', None):
            self.rv_split_history.loading_lock = False
            self.rv_split_history.scroll_y = 1.0
            self.rv_split_history.data = []
            self.rv_split_history.refresh_from_data()

        clean_remote_base = self._split_working_url.replace('/api/submit_order', '').replace('/api/ping', '')
        local_url = f'{self.api_base}/api/history?start_date={start_date_str}&end_date={end_date_str}'
        remote_url = f'{clean_remote_base}/api/history?start_date={start_date_str}&end_date={end_date_str}'

        styles = {
            DOC_BS: ((1, 0.92, 0.92, 1), (0.8, 0.1, 0.1, 1), 'SORTIE'),
            DOC_BA: ((0.92, 1, 0.92, 1), (0.1, 0.6, 0.1, 1), 'ENTRÉE'),
            DOC_RC: ((1, 0.95, 0.85, 1), (0.8, 0.5, 0, 1), 'RET. CLIENT'),
            DOC_RF: ((0.92, 0.85, 1, 1), (0.5, 0, 0.8, 1), 'RET. FOURN'),
        }

        self._split_ctx = {
            'gen': gen,
            'local_base': self.api_base,
            'local_pin': self.local_pin,
            'clean_remote_base': clean_remote_base,
            'remote_pin': self.remote_pin,
            'styles': styles,
        }

        local_name = self.local_name
        remote_name = self.remote_name
        local_pin = self.local_pin
        remote_pin = self.remote_pin

        def _worker():
            def _get_hist(url: str, pin: str):
                try:
                    r = requests.get(url, headers=ApiClient.build_headers(pin), timeout=15, verify=False)
                    if r.status_code == 200:
                        data = r.json()
                        return data if isinstance(data, list) else []
                except Exception:
                    pass
                return []

            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
                fut_loc = ex.submit(_get_hist, local_url, local_pin)
                fut_rem = ex.submit(_get_hist, remote_url, remote_pin)
                loc_data = fut_loc.result()
                rem_data = fut_rem.result()

            if gen != getattr(self, '_split_fetch_gen', 0):
                return

            def _doc_code(it: dict) -> str:
                return str(it.get('desc', '')).strip()[:2].upper()

            def _belongs(it: dict, target: str) -> bool:
                if _doc_code(it) not in (DOC_BS, DOC_BA, DOC_RC, DOC_RF):
                    return False
                ent = str(it.get('entity', '')).lower().strip()
                tgt = target.lower().strip()
                if ent == tgt:
                    return True
                txt = f"{it.get('desc', '')} {it.get('notes', '')}".lower()
                return bool(re.search(rf'(?:vers|depuis|de):\s*{re.escape(tgt)}(?:\s|$| \[id:tr-)', txt))

            def _sync_id(it: dict):
                for fld in ('sync_id', 'notes', 'desc'):
                    m = re.search(r'\[ID:(.*?)\]', str(it.get(fld, '') or ''))
                    if m:
                        return m.group(1).strip()
                return None

            def _parse_ts(it: dict):
                raw = str(it.get('time', '') or '').strip()[:19]
                for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M'):
                    try:
                        return datetime.strptime(raw, fmt)
                    except Exception:
                        continue
                return None

            def _abs_amt(it: dict) -> float:
                try:
                    return abs(float(it.get('amount', 0) or 0))
                except Exception:
                    return 0.0

            loc_f = [i for i in loc_data if _belongs(i, remote_name)]
            rem_f = [i for i in rem_data if _belongs(i, local_name)]
            mirror_type = {DOC_BS: DOC_BA, DOC_BA: DOC_BS, DOC_RC: DOC_RF, DOC_RF: DOC_RC}

            rem_meta = [
                {
                    'item': r,
                    'uid': idx,
                    'type': _doc_code(r),
                    'sid': _sync_id(r),
                    'ts': _parse_ts(r),
                    'amt': _abs_amt(r),
                }
                for idx, r in enumerate(rem_f)
            ]
            rem_by_sid = {}
            rem_by_type = {}
            for rm in rem_meta:
                if rm['sid']:
                    rem_by_sid.setdefault(rm['sid'], []).append(rm)
                rem_by_type.setdefault(rm['type'], []).append(rm)

            matched_rem_uids = set()
            matched_loc_indices = set()
            pair_map = {}

            for l_idx, loc_it in enumerate(loc_f):
                l_sid = _sync_id(loc_it)
                l_type = _doc_code(loc_it)
                tgt_t = mirror_type.get(l_type, '')
                if not l_sid:
                    continue
                for rm in rem_by_sid.get(l_sid, []):
                    if rm['uid'] not in matched_rem_uids and rm['type'] == tgt_t:
                        matched_rem_uids.add(rm['uid'])
                        matched_loc_indices.add(l_idx)
                        pair_map[l_idx] = rm['item']
                        break

            for l_idx, loc_it in enumerate(loc_f):
                if l_idx in matched_loc_indices:
                    continue
                l_type = _doc_code(loc_it)
                tgt_t = mirror_type.get(l_type, '')
                l_ts = _parse_ts(loc_it)
                l_amt = _abs_amt(loc_it)

                best_rm = None
                best_score = None
                for rm in rem_by_type.get(tgt_t, []):
                    if rm['uid'] in matched_rem_uids:
                        continue
                    r_ts = rm['ts']
                    r_amt = rm['amt']
                    dt_sec = abs((r_ts - l_ts).total_seconds()) if (l_ts and r_ts) else 999999.0

                    both_positive = l_amt > 0.01 and r_amt > 0.01
                    same_amt = abs(r_amt - l_amt) < 0.5
                    is_bs_zero_pair = l_type in (DOC_BS, DOC_BA) and (l_amt <= 0.01 or r_amt <= 0.01)

                    if both_positive:
                        if not same_amt:
                            continue
                        score = (0, dt_sec)
                    elif is_bs_zero_pair:
                        if dt_sec > 300.0:
                            continue
                        score = (1, dt_sec)
                    else:
                        if dt_sec > 300.0:
                            continue
                        score = (2, dt_sec)

                    if best_score is None or score < best_score:
                        best_score = score
                        best_rm = rm

                if best_rm is not None:
                    matched_rem_uids.add(best_rm['uid'])
                    matched_loc_indices.add(l_idx)
                    pair_map[l_idx] = best_rm['item']

            pairs = [(loc_it, pair_map.get(l_idx)) for l_idx, loc_it in enumerate(loc_f)]
            for rm in rem_meta:
                if rm['uid'] not in matched_rem_uids:
                    pairs.append((None, rm['item']))

            pairs.sort(key=lambda p: str((p[0] or p[1]).get('time', '')), reverse=True)
            Clock.schedule_once(lambda dt: self._apply_split_source(pairs, gen), 0)

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_split_source(self, pairs: list, gen: int):
        if gen != getattr(self, '_split_fetch_gen', 0):
            return
        if not getattr(self, 'split_hist_dialog', None) or not self.split_hist_dialog.parent:
            return
        if not pairs:
            self.split_list_source = []
            self.split_page_offset = 0
            self.is_loading_more_split = False
            if getattr(self, 'lbl_split_status', None):
                self.lbl_split_status.text = 'Aucun transfert trouvé.'
                self.lbl_split_status.height = dp(34)
                self.lbl_split_status.opacity = 1
            if getattr(self, 'rv_split_history', None):
                self._preserve_rv_scroll_on_append(self.rv_split_history, [], reset=True)
            return

        if getattr(self, 'lbl_split_status', None):
            self.lbl_split_status.text = ''
            self.lbl_split_status.height = 0
            self.lbl_split_status.opacity = 0

        self.split_list_source = pairs
        self.split_page_offset = 0
        self.is_loading_more_split = False
        if getattr(self, 'rv_split_history', None):
            self.rv_split_history.loading_lock = False
            self.rv_split_history.refresh_from_data()
        self._load_more_split_history(reset=True)

    def _load_more_split_history(self, reset: bool = False):
        if getattr(self, 'is_loading_more_split', False) and not reset:
            return
        if reset:
            self.split_page_offset = 0
            self.is_loading_more_split = False
            if getattr(self, 'rv_split_history', None):
                self.rv_split_history.loading_lock = False
                self.rv_split_history.scroll_y = 1.0
                self.rv_split_history.data = []

        src = getattr(self, 'split_list_source', [])
        total_items = len(src)
        if self.split_page_offset >= total_items:
            self.is_loading_more_split = False
            if getattr(self, 'rv_split_history', None):
                self.rv_split_history.loading_lock = False
            return

        ctx = dict(getattr(self, '_split_ctx', None) or {})
        if ctx.get('gen') != getattr(self, '_split_fetch_gen', 0):
            self.is_loading_more_split = False
            if getattr(self, 'rv_split_history', None):
                self.rv_split_history.loading_lock = False
            return

        self.is_loading_more_split = True
        start = self.split_page_offset
        batch_size = getattr(self, 'split_batch_size', 15)
        end = min(start + batch_size, total_items)
        batch = src[start:end]
        threading.Thread(
            target=self._process_split_batch,
            args=(batch, start, end, reset, ctx),
            daemon=True,
        ).start()

    def _process_split_batch(self, batch: list, start: int, end: int, reset: bool, ctx: dict):
        gen = ctx.get('gen', 0)
        if gen != getattr(self, '_split_fetch_gen', 0):
            return

        local_base = ctx['local_base']
        clean_remote_base = ctx['clean_remote_base']
        remote_pin = ctx['remote_pin']
        styles = ctx['styles']

        def _doc_code(it: dict) -> str:
            return str(it.get('desc', '')).strip()[:2].upper()

        def _pair_cache_key(loc_it: dict, rem_it: dict) -> tuple:
            return (
                local_base,
                clean_remote_base,
                str(loc_it.get('id', '')),
                str(rem_it.get('id', '')),
                str(loc_it.get('time', '')),
                str(rem_it.get('time', '')),
                str(loc_it.get('amount', '')),
                str(rem_it.get('amount', '')),
            )

        def _item_cache_key(base: str, it: dict) -> tuple:
            is_tr = 'true' if it.get('is_transfer') else 'false'
            return (base, str(it.get('id', '')), is_tr)

        def _side_dict(item, is_local: bool, fallback_item=None, is_missing_local: bool = False, verify_state=None, counterpart_item=None) -> dict:
            if not item:
                return {
                    'is_missing': True,
                    'source_item': fallback_item,
                    'is_missing_local': is_missing_local,
                }
            dt_code = _doc_code(item)
            bg_c, txt_c, lbl_doc = styles.get(dt_code, ((1, 1, 1, 1), (0.2, 0.2, 0.2, 1), dt_code))
            amt = abs(FinancialEngine.to_decimal(item.get('amount', 0)))
            return {
                'is_missing': False,
                'item': item,
                'counterpart_item': counterpart_item,
                'is_local': is_local,
                'remote_base': clean_remote_base,
                'remote_pin': remote_pin,
                'bg_color': bg_c,
                'txt_color': txt_c,
                'lbl_doc': lbl_doc,
                'ref': str(item.get('desc', '')).split(' ')[0],
                'amt_text': FinancialEngine.format_money(amt),
                'time_str': str(item.get('time', ''))[:16],
                'verify_state': verify_state,
            }

        now_ts = time.time()
        rv_rows = []
        pairs_to_verify = []
        verify_cache = getattr(self, '_split_verify_cache', {})
        items_cache = getattr(self, '_split_items_cache', {})

        for offset_i, (loc_it, rem_it) in enumerate(batch):
            r_idx = start + offset_i
            v_state = None
            if loc_it and rem_it:
                c_key = _pair_cache_key(loc_it, rem_it)
                cached = verify_cache.get(c_key)
                loc_has_items = _item_cache_key(local_base, loc_it) in items_cache
                rem_has_items = _item_cache_key(clean_remote_base, rem_it) in items_cache
                if cached and loc_has_items and rem_has_items and (now_ts - cached[1]) < 300.0:
                    v_state = cached[0]
                else:
                    v_state = 'checking'
                    pairs_to_verify.append((r_idx, loc_it, rem_it, c_key))
            rv_rows.append({
                'left_data': _side_dict(loc_it, True, fallback_item=rem_it, is_missing_local=True, verify_state=v_state, counterpart_item=rem_it),
                'right_data': _side_dict(rem_it, False, fallback_item=loc_it, is_missing_local=False, verify_state=v_state, counterpart_item=loc_it),
            })

        self._append_split_to_rv(rv_rows, end, reset, pairs_to_verify, ctx)

    @mainthread
    def _append_split_to_rv(self, new_data: list, new_offset: int, reset: bool, pairs_to_verify: list, ctx: dict):
        if ctx.get('gen') != getattr(self, '_split_fetch_gen', 0):
            return
        if not getattr(self, 'split_hist_dialog', None) or not self.split_hist_dialog.parent:
            self.is_loading_more_split = False
            return
        if not getattr(self, 'rv_split_history', None):
            self.is_loading_more_split = False
            return

        self.split_page_offset = new_offset
        self._preserve_rv_scroll_on_append(self.rv_split_history, new_data, reset=reset)
        self.is_loading_more_split = False

        if pairs_to_verify:
            self._verify_split_batch(pairs_to_verify, ctx)

    def _verify_split_batch(self, pairs_to_verify: list, ctx: dict):
        import concurrent.futures
        from requests.adapters import HTTPAdapter

        if not pairs_to_verify:
            return

        gen = ctx['gen']
        local_base = ctx['local_base']
        local_pin = ctx['local_pin']
        clean_remote_base = ctx['clean_remote_base']
        remote_pin = ctx['remote_pin']

        def _item_cache_key(base: str, it: dict) -> tuple:
            is_tr = 'true' if it.get('is_transfer') else 'false'
            return (base, str(it.get('id', '')), is_tr)

        def _compare_items_exact(items_a: list, items_b: list) -> str:
            if not isinstance(items_a, list) or not isinstance(items_b, list):
                return 'error'
            if not items_a or not items_b:
                return 'mismatch'

            both_all_bc = (
                all(str(x.get('barcode', '') or '').strip() for x in items_a)
                and all(str(x.get('barcode', '') or '').strip() for x in items_b)
            )

            def _build_map(items_list: list) -> dict:
                acc = {}
                for it in items_list:
                    bc = str(it.get('barcode', '') or '').strip()
                    nm = ' '.join(str(it.get('name', '') or '').strip().lower().split())
                    key = ('bc', bc) if (both_all_bc and bc) else ('nm', nm)
                    q = FinancialEngine.to_decimal(it.get('qty', 0))
                    acc[key] = acc.get(key, Decimal('0')) + q
                return acc

            map_a = _build_map(items_a)
            map_b = _build_map(items_b)
            if set(map_a.keys()) != set(map_b.keys()):
                return 'mismatch'
            for k, q_a in map_a.items():
                if abs(q_a - map_b[k]) > Decimal('0.0001'):
                    return 'mismatch'
            return 'match'

        pending_updates = {}
        updates_lock = threading.Lock()
        flush_scheduled = {'flag': False}

        def _flush_ui(dt=0):
            if gen != getattr(self, '_split_fetch_gen', 0):
                return
            if not getattr(self, 'split_hist_dialog', None) or not self.split_hist_dialog.parent:
                return
            rv = getattr(self, 'rv_split_history', None)
            if not rv or not rv.data:
                return
            if getattr(rv, '_restoring_scroll', False):
                Clock.schedule_once(_flush_ui, 0.06)
                return

            with updates_lock:
                flush_scheduled['flag'] = False
                batch = dict(pending_updates)
                pending_updates.clear()

            changed = False
            for r_idx, state in batch.items():
                if 0 <= r_idx < len(rv.data):
                    row = rv.data[r_idx]
                    if row.get('left_data') and not row['left_data'].get('is_missing'):
                        row['left_data']['verify_state'] = state
                        changed = True
                    if row.get('right_data') and not row['right_data'].get('is_missing'):
                        row['right_data']['verify_state'] = state
                        changed = True
            if changed:
                rv.refresh_from_data()

        def _queue_update(r_idx: int, state: str):
            with updates_lock:
                pending_updates[r_idx] = state
                should_sched = not flush_scheduled['flag']
                if should_sched:
                    flush_scheduled['flag'] = True
            if should_sched:
                Clock.schedule_once(_flush_ui, 0.14)

        def _verify_worker():
            sess = requests.Session()
            adapter = HTTPAdapter(pool_connections=6, pool_maxsize=6)
            sess.mount('http://', adapter)
            sess.mount('https://', adapter)
            loc_hdrs = ApiClient.build_headers(local_pin)
            rem_hdrs = ApiClient.build_headers(remote_pin)

            def _fetch_det(base: str, hdrs: dict, it: dict):
                is_tr = 'true' if it.get('is_transfer') else 'false'
                u = f"{base}/api/get_transaction_details?id={it['id']}&is_transfer={is_tr}"
                for attempt in range(2):
                    try:
                        r = sess.get(u, headers=hdrs, timeout=12, verify=False)
                        if r.status_code == 200:
                            j = r.json()
                            if isinstance(j, dict) and j.get('status') != 'error':
                                return j.get('items', [])
                    except Exception:
                        if attempt == 0:
                            time.sleep(0.15)
                return None

            def _verify_one(task: tuple):
                r_idx, loc_it, rem_it, c_key = task
                if gen != getattr(self, '_split_fetch_gen', 0):
                    return
                if not getattr(self, 'split_hist_dialog', None) or not self.split_hist_dialog.parent:
                    return
                items_loc = _fetch_det(local_base, loc_hdrs, loc_it)
                if gen != getattr(self, '_split_fetch_gen', 0):
                    return
                items_rem = _fetch_det(clean_remote_base, rem_hdrs, rem_it)
                if items_loc is None or items_rem is None:
                    state = 'error'
                else:
                    now_t = time.time()
                    self._split_items_cache[_item_cache_key(local_base, loc_it)] = (items_loc, now_t)
                    self._split_items_cache[_item_cache_key(clean_remote_base, rem_it)] = (items_rem, now_t)
                    state = _compare_items_exact(items_loc, items_rem)
                    self._split_verify_cache[c_key] = (state, now_t)
                _queue_update(r_idx, state)

            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                    futs = [pool.submit(_verify_one, t) for t in pairs_to_verify]
                    for f in futs:
                        if gen != getattr(self, '_split_fetch_gen', 0):
                            break
                        try:
                            f.result()
                        except Exception:
                            pass
                Clock.schedule_once(_flush_ui, 0)
            finally:
                try:
                    sess.close()
                except Exception:
                    pass

        threading.Thread(target=_verify_worker, daemon=True).start()

    def fetch_split_item_details(self, item_data: dict, is_local: bool, remote_base_url: str, remote_pin: str, counterpart_item=None):
        import concurrent.futures

        self._split_det_gen = getattr(self, '_split_det_gen', 0) + 1
        det_gen = self._split_det_gen
        self.notify('Chargement des détails...', 'info')

        is_tr_str = 'true' if item_data.get('is_transfer') else 'false'
        base = self.api_base if is_local else remote_base_url
        pin = self.local_pin if is_local else remote_pin
        url = f"{base}/api/get_transaction_details?id={item_data['id']}&is_transfer={is_tr_str}"

        other_base = remote_base_url if is_local else self.api_base
        other_pin = remote_pin if is_local else self.local_pin
        other_url = None
        other_cache_key = None
        if counterpart_item:
            other_tr_str = 'true' if counterpart_item.get('is_transfer') else 'false'
            other_url = f"{other_base}/api/get_transaction_details?id={counterpart_item['id']}&is_transfer={other_tr_str}"
            other_cache_key = (other_base, str(counterpart_item.get('id', '')), other_tr_str)

        def _worker():
            def _get_det(u: str, p: str):
                for attempt in range(2):
                    try:
                        r = requests.get(u, headers=ApiClient.build_headers(pin=p), timeout=12, verify=False)
                        if r.status_code == 200:
                            j = r.json()
                            if isinstance(j, dict):
                                return j
                    except Exception:
                        if attempt == 0:
                            time.sleep(0.15)
                return None

            other_items = None
            cached_other = None
            if other_cache_key and hasattr(self, '_split_items_cache'):
                c_entry = self._split_items_cache.get(other_cache_key)
                if c_entry is not None:
                    cached_other = c_entry[0]

            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
                fut_cur = ex.submit(_get_det, url, pin)
                fut_oth = ex.submit(_get_det, other_url, other_pin) if (other_url and cached_other is None) else None
                res = fut_cur.result()
                if cached_other is not None:
                    other_items = cached_other
                elif fut_oth is not None:
                    oth_res = fut_oth.result()
                    if isinstance(oth_res, dict) and oth_res.get('status') != 'error':
                        other_items = oth_res.get('items', [])
                        if other_cache_key:
                            if not hasattr(self, '_split_items_cache'):
                                self._split_items_cache = {}
                            self._split_items_cache[other_cache_key] = (other_items, time.time())

            def _apply(dt):
                if det_gen != getattr(self, '_split_det_gen', 0):
                    return
                if not isinstance(res, dict) or res.get('status') == 'error':
                    self.notify('Erreur chargement détails', 'error')
                    return
                row_copy = dict(item_data)
                for k in ('purchase_location', 'location', 'source_location'):
                    if res.get(k):
                        row_copy[k] = res[k]
                row_copy['_from_split_history'] = True
                if counterpart_item:
                    if other_items is not None:
                        row_copy['_counterpart_items'] = other_items
                        row_copy['_counterpart_error'] = False
                    else:
                        row_copy.pop('_counterpart_items', None)
                        row_copy['_counterpart_error'] = True
                else:
                    row_copy.pop('_counterpart_items', None)
                    row_copy['_counterpart_error'] = False
                self.show_server_transaction_details(row_copy, res)

            Clock.schedule_once(_apply, 0)

        threading.Thread(target=_worker, daemon=True).start()

    def _force_sync_missing_transfer(self, source_item: dict, is_missing_local: bool):
        if self.is_transaction_in_progress:
            return
        self.is_transaction_in_progress = True
        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, height=dp(100), padding=dp(15))
        content.add_widget(MDSpinner(size_hint=(None, None), size=(dp(40), dp(40)), pos_hint={'center_x': 0.5}))
        content.add_widget(MDLabel(text='Lecture et synchronisation du catalogue...', halign='center', bold=True))
        self.prep_dialog = MDDialog(title='Préparation panier', type='custom', content_cls=content, auto_dismiss=False, size_hint=(0.85, None), radius=[18, 18, 18, 18])
        self.prep_dialog.open()

        remote_base = self._split_working_url.replace('/api/submit_order', '').replace('/api/ping', '')
        src_base, src_pin = (remote_base, self.remote_pin) if is_missing_local else (self.api_base, self.local_pin)
        tgt_base, tgt_pin, tgt_ent = (self.api_base, self.local_pin, self.remote_name) if is_missing_local else (remote_base, self.remote_pin, self.local_name)
        is_tr_str = 'true' if source_item.get('is_transfer') else 'false'

        def _fetch_full_bc_map(base_url: str, pin: str) -> dict:
            bc_map = {}
            hdrs = ApiClient.build_headers(pin=pin)
            offset = 0
            page_limit = 200
            while True:
                r = requests.get(f'{base_url}/api/products?offset={offset}&limit={page_limit}', headers=hdrs, timeout=15, verify=False)
                if r.status_code != 200:
                    break
                payload = r.json()
                total_srv = int(payload.get('total', 0) or 0) if isinstance(payload, dict) else 0
                batch = self._unwrap_product_list(payload)
                if not batch:
                    break
                for p in batch:
                    bc = str(p.get('barcode', '')).strip()
                    if bc:
                        bc_map[bc] = int(p.get('id', 0))
                offset += len(batch)
                if len(batch) < page_limit or (total_srv > 0 and offset >= total_srv):
                    break
            return bc_map

        def _worker():
            try:
                det_res = requests.get(
                    f"{src_base}/api/get_transaction_details?id={source_item.get('id')}&is_transfer={is_tr_str}",
                    headers=ApiClient.build_headers(pin=src_pin),
                    timeout=12,
                    verify=False,
                )
                if det_res.status_code != 200:
                    Clock.schedule_once(lambda dt: _fail('Erreur lecture document source.'), 0)
                    return
                res = det_res.json()
                items = res.get('items', []) if isinstance(res, dict) else []
                if not items:
                    Clock.schedule_once(lambda dt: _fail('Aucun article trouvé.'), 0)
                    return

                src_type = str(source_item.get('desc', ''))[:2].upper()
                target_doc_type = {DOC_BS: DOC_BA, DOC_BA: DOC_BS, DOC_RC: DOC_RF, DOC_RF: DOC_RC}.get(src_type)
                if not target_doc_type:
                    Clock.schedule_once(lambda dt: _fail(f'Type {src_type} non supporté.'), 0)
                    return

                bc_map = _fetch_full_bc_map(tgt_base, tgt_pin)
                if not bc_map:
                    if is_missing_local:
                        src_list = self._unwrap_product_list(self.cache_store.get('products').get('data', [])) if self.cache_store.exists('products') else self.all_products_raw
                        for lp in src_list:
                            bc = str(lp.get('barcode', '')).strip()
                            if bc:
                                bc_map[bc] = int(lp.get('id', 0))
                    else:
                        r_cache = load_safe_store(self.user_data_dir, 'remote_stores_cache.json')
                        c_key = f"store_{self._split_target_server.get('name', 'Inconnu').replace(' ', '_')}"
                        if r_cache.exists(c_key):
                            for rp in r_cache.get(c_key).get('products', []):
                                bc = str(rp.get('barcode', '')).strip()
                                if bc:
                                    bc_map[bc] = int(rp.get('id', 0))

                new_cart = []
                for item in items:
                    item_bc = str(item.get('barcode', '')).strip()
                    if not item_bc and not is_missing_local:
                        m = next((p for p in self.all_products_raw if str(p.get('id')) == str(item.get('id'))), None)
                        item_bc = str(m.get('barcode', '')).strip() if m else ''
                    if not item_bc or item_bc not in bc_map:
                        err_txt = f"Produit '{item.get('name')}' sans Code-Barres ou introuvable dans le magasin cible ({tgt_ent})."
                        Clock.schedule_once(lambda dt, m=err_txt: _blocked(m), 0)
                        return
                    new_cart.append({
                        'id': bc_map[item_bc],
                        'barcode': item_bc,
                        'qty': float(item.get('qty', 0)),
                        'price': float(item.get('price', 0)),
                        'tva': float(item.get('tva', 0)),
                        'name': str(item.get('name', '')),
                    })

                Clock.schedule_once(lambda dt: _ready(new_cart, target_doc_type), 0)
            except Exception:
                Clock.schedule_once(lambda dt: _fail('Erreur réseau.'), 0)

        def _fail(msg: str):
            if getattr(self, 'prep_dialog', None):
                self.prep_dialog.dismiss()
            self.is_transaction_in_progress = False
            self.notify(msg, 'error')

        def _blocked(msg: str):
            if getattr(self, 'prep_dialog', None):
                self.prep_dialog.dismiss()
            self.is_transaction_in_progress = False
            self.show_server_error_dialog('Opération bloquée', msg)

        def _ready(new_cart: list, target_doc_type: str):
            orig_ts = str(source_item.get('time', ''))
            if len(orig_ts) == 16:
                orig_ts += ':00'
            elif not orig_ts:
                orig_ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

            self.cart = new_cart
            self.current_mode = {DOC_BS: 'remote_transfer_out', DOC_BA: 'remote_transfer_in', DOC_RF: 'remote_return_supplier', DOC_RC: 'remote_return_client'}.get(target_doc_type, 'remote_transfer_out')
            self.target_remote_server = {'name': tgt_ent}
            self.selected_entity = {'id': None, 'name': tgt_ent}
            self.forced_miroir_data = {
                'target_url': f'{tgt_base}/api/submit_order',
                'target_headers': ApiClient.build_headers(pin=tgt_pin),
                'target_doc_type': target_doc_type,
                'target_entity_name': tgt_ent,
                'timestamp': orig_ts,
                'time': str(source_item.get('time', '')),
                'desc': str(source_item.get('desc', '')),
            }
            if getattr(self, 'prep_dialog', None):
                self.prep_dialog.dismiss()
            if getattr(self, 'split_hist_dialog', None):
                self.split_hist_dialog.dismiss()
            self.update_cart_button()
            self.refresh_cart_screen_items()
            self.sm.transition.direction = 'left'
            self.sm.current = 'cart'
            self.is_transaction_in_progress = False
            self.notify('Veuillez valider le panier.', 'success')

        threading.Thread(target=_worker, daemon=True).start()

    def _execute_forced_miroir_sync(self, paid_amount=0.0, payment_method: str = ''):
        if getattr(self, 'pay_dialog', None):
            self.pay_dialog.dismiss()
            self.pay_dialog = None
        content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, height=dp(130), padding=dp(15))
        icon_box = MDFloatLayout(size_hint_y=None, height=dp(50))
        spinner = MDSpinner(size_hint=(None, None), size=(dp(40), dp(40)), pos_hint={'center_x': 0.5, 'center_y': 0.5})
        check_icon = MDIcon(icon='check-circle', font_size='0sp', theme_text_color='Custom', text_color=(0, 0.7, 0.2, 1), pos_hint={'center_x': 0.5, 'center_y': 0.5}, opacity=0)
        icon_box.add_widget(spinner)
        icon_box.add_widget(check_icon)
        content.add_widget(icon_box)
        lbl_status = MDLabel(text='Envoi en cours...', halign='center', bold=True)
        content.add_widget(lbl_status)
        sync_dlg = MDDialog(title='Validation du Miroir', type='custom', content_cls=content, auto_dismiss=False, size_hint=(0.85, None), radius=[18, 18, 18, 18])
        sync_dlg.open()

        data = self.forced_miroir_data
        ht, _ = FinancialEngine.calculate_cart_totals(self.cart, False)
        payload = {
            'doc_type': data['target_doc_type'],
            'items': self.cart,
            'user_name': self.current_user_name,
            'timestamp': data['timestamp'],
            'purchase_location': LOC_STORE,
            'entity_name': data['target_entity_name'],
            'entity': data['target_entity_name'],
            'payment_info': {
                'amount': float(FinancialEngine.quantize_money(paid_amount)),
                'total': float(ht),
                'method': payment_method or ServerProtocol.PAY_CASH,
                'timbre': 0.0,
            },
            'is_transfer': True,
            'notes': data['desc'],
        }

        def _on_ok(req, res):
            if isinstance(res, dict) and res.get('status') == 'success':
                spinner.active = False
                spinner.opacity = 0
                lbl_status.text = 'Opération réussie !'
                lbl_status.theme_text_color = 'Custom'
                lbl_status.text_color = (0, 0.7, 0.2, 1)
                check_icon.opacity = 1
                Animation(font_size=dp(55), d=0.4, t='out_back').start(check_icon)

                def _done(dt):
                    sync_dlg.dismiss()
                    self.forced_miroir_data = None
                    self.cart = []
                    self.update_cart_button()
                    self.go_back()

                Clock.schedule_once(_done, 1.3)
            else:
                sync_dlg.dismiss()
                self.show_server_error_dialog('Refus du serveur', ServerProtocol.translate_server_error_fr(res.get('message', '') if isinstance(res, dict) else ''))

        def _on_fail(req, err):
            sync_dlg.dismiss()
            _, msg = ApiClient.extract_error_message(req, err)
            self.show_server_error_dialog('Erreur', msg)

        UrlRequest(data['target_url'], req_body=json.dumps(payload), req_headers=data['target_headers'], method='POST', on_success=_on_ok, on_failure=_on_fail, on_error=_on_fail)

    def open_sync_articles_dialog(self, instance):
        if self.is_syncing_articles:
            self.notify('Synchronisation déjà en cours...', 'warning')
            return
        self.sync_servers_list = list(self.store.get('servers_config').get('list', []))
        self.sync_selected_stores = {i: True for i in range(len(self.sync_servers_list))}
        self.sync_status_icons, self.sync_checkboxes, self.sync_status_labels = {}, {}, {}

        content = MDBoxLayout(orientation='vertical', size_hint_y=None, height=min(dp(640), Window.height * 0.86), spacing=dp(8), padding=[0, dp(2), 0, 0])

        def _trigger(x=None):
            if getattr(self, 'is_refreshing_sync', False):
                return
            self.is_refreshing_sync = True
            self.btn_refresh_sync.disabled = True
            self.btn_start_sync.disabled = True
            for idx, lbl in self.sync_status_labels.items():
                lbl.text = 'Vérif...'
                lbl.theme_text_color = 'Hint'
                self.sync_status_icons[idx].icon = 'timer-sand'
                self.sync_checkboxes[idx].disabled = True
            self._check_sync_connections()

        header_card = MDCard(orientation='horizontal', size_hint_y=None, height=dp(44), radius=[11], elevation=0, md_bg_color=(0.94, 0.97, 1, 1), line_color=(0.80, 0.88, 0.97, 1), line_width=1, padding=[dp(12), 0, dp(6), 0], spacing=dp(8))
        header_card.add_widget(MDLabel(text='Unifier les articles et codes-barres des magasins.', theme_text_color='Secondary', font_style='Caption', size_hint_x=1, pos_hint={'center_y': 0.5}))
        self.btn_refresh_sync = self._ui_icon_pill('refresh', (0.86, 0.92, 1, 1), (0.09, 0.44, 0.84, 1), on_release=_trigger, size_dp=32, radius=9, icon_size='18sp')
        header_card.add_widget(self.btn_refresh_sync)
        content.add_widget(header_card)

        scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
        list_layout = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(7), padding=[dp(2), dp(2), dp(2), dp(4)])
        for orig_idx, srv in sorted(enumerate(self.sync_servers_list), key=lambda x: str(x[1].get('name', '')).lower()):
            card = MDCard(orientation='horizontal', padding=[dp(6), 0, dp(12), 0], spacing=dp(8), size_hint_y=None, height=dp(54), radius=[12], elevation=0, md_bg_color=(0.985, 0.99, 1, 1), line_color=(0.87, 0.89, 0.94, 1), line_width=1)
            chk = MDCheckbox(active=True, size_hint=(None, None), size=(dp(40), dp(40)), pos_hint={'center_y': 0.5})
            chk.bind(active=lambda inst, val, idx=orig_idx: self.sync_selected_stores.__setitem__(idx, val))
            self.sync_checkboxes[orig_idx] = chk
            card.add_widget(chk)
            card.add_widget(
                MDLabel(
                    text=self.fix_text(srv.get('name', f'Magasin {orig_idx + 1}')),
                    bold=True,
                    font_style='Subtitle2',
                    font_size='14.5sp',
                    theme_text_color='Primary',
                    size_hint_x=1,
                    max_lines=1,
                    shorten=True,
                    valign='middle',
                    pos_hint={'center_y': 0.5},
                )
            )
            lbl_status = MDLabel(
                text='Vérif...',
                font_style='Caption',
                font_size='12sp',
                bold=True,
                theme_text_color='Hint',
                halign='right',
                valign='middle',
                size_hint_x=None,
                width=dp(74),
                max_lines=1,
                pos_hint={'center_y': 0.5},
            )
            self.sync_status_labels[orig_idx] = lbl_status
            card.add_widget(lbl_status)
            icon_st = MDIcon(icon='timer-sand', theme_text_color='Hint', font_size='21sp', size_hint=(None, None), size=(dp(22), dp(22)), pos_hint={'center_y': 0.5})
            self.sync_status_icons[orig_idx] = icon_st
            card.add_widget(icon_st)
            list_layout.add_widget(card)
        scroll.add_widget(list_layout)
        content.add_widget(scroll)

        self.btn_start_sync = self._ui_card_btn('DÉMARRER', (0.09, 0.44, 0.84, 1), icon='cloud-sync', size_hint_x=0.62, height=46, elevation=1, on_release=self.execute_articles_sync)
        self.btn_start_sync.disabled = True
        btns = MDBoxLayout(orientation='horizontal', spacing=dp(10), size_hint=(1, None), height=dp(46))
        btns.add_widget(self._ui_card_btn('ANNULER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), size_hint_x=0.38, height=46, on_release=lambda x: self.sync_articles_dialog.dismiss()))
        btns.add_widget(self.btn_start_sync)
        content.add_widget(btns)

        self.sync_articles_dialog = MDDialog(
            title='Synchronisation des Magasins',
            type='custom',
            content_cls=content,
            size_hint=(0.95, None),
            radius=[18, 18, 18, 18],
            buttons=[],
        )
        self._fit_dialog(self.sync_articles_dialog, top_pad=14, side_pad=12, bottom_pad=12, spacer_top=4)
        self.sync_articles_dialog.open()
        _trigger()

    def _check_sync_connections(self):
        if getattr(self, 'sync_failsafe_event', None):
            self.sync_failsafe_event.cancel()
        self.sync_stores_total = len(self.sync_servers_list)
        self.sync_stores_done = 0
        for idx, srv in enumerate(self.sync_servers_list):
            threading.Thread(target=self._fast_sync_ping_thread, args=(idx, srv), daemon=True).start()

        def _unlock(dt):
            self.is_refreshing_sync = False
            if hasattr(self, 'btn_refresh_sync'):
                self.btn_refresh_sync.disabled = False
            if hasattr(self, 'btn_start_sync'):
                self.btn_start_sync.disabled = False
            for idx, lbl in getattr(self, 'sync_status_labels', {}).items():
                if lbl.text in ('Vérif...', 'Vérification...'):
                    self._update_sync_status_ui(idx, None, False)

        self.sync_failsafe_event = Clock.schedule_once(_unlock, 3.5)

    def _fast_sync_ping_thread(self, idx: int, srv: dict):
        urls = ApiClient.candidate_urls(srv.get('local_ip', ''), srv.get('ext_ip', ''), '/api/ping')
        headers = ApiClient.build_headers(pin=srv.get('pin', ''), extra={'Connection': 'close'})
        is_online, working_base = False, None
        for url in urls:
            try:
                res = requests.get(url, headers=headers, timeout=1.5, verify=False)
                if res.status_code == 200:
                    is_online = True
                    working_base = url.rsplit('/api/ping', 1)[0]
                    break
            except Exception:
                continue
        Clock.schedule_once(lambda dt: self._handle_sync_ping_result(idx, working_base, is_online), 0)

    def _handle_sync_ping_result(self, idx: int, working_url, is_online: bool):
        self._update_sync_status_ui(idx, working_url, is_online)
        self.sync_stores_done += 1
        if self.sync_stores_done >= self.sync_stores_total:
            self.is_refreshing_sync = False
            if hasattr(self, 'btn_refresh_sync'):
                self.btn_refresh_sync.disabled = False
            if hasattr(self, 'btn_start_sync'):
                self.btn_start_sync.disabled = False
            if getattr(self, 'sync_failsafe_event', None):
                self.sync_failsafe_event.cancel()

    @mainthread
    def _update_sync_status_ui(self, index: int, working_url, is_online: bool):
        if not getattr(self, 'sync_articles_dialog', None) or not self.sync_articles_dialog.parent:
            return
        self.sync_servers_list[index]['_working_url'] = working_url
        icon_w = self.sync_status_icons.get(index)
        chk_w = self.sync_checkboxes.get(index)
        lbl_w = self.sync_status_labels.get(index)
        if is_online:
            icon_w.icon, icon_w.text_color, icon_w.theme_text_color = 'wifi', (0.04, 0.62, 0.25, 1), 'Custom'
            lbl_w.text, lbl_w.theme_text_color, lbl_w.text_color = 'En ligne', 'Custom', (0.04, 0.62, 0.25, 1)
            chk_w.disabled, chk_w.active = False, True
            self.sync_selected_stores[index] = True
        else:
            icon_w.icon, icon_w.text_color, icon_w.theme_text_color = 'wifi-off', (0.82, 0.12, 0.12, 1), 'Custom'
            lbl_w.text, lbl_w.theme_text_color = 'Hors ligne', 'Error'
            chk_w.active, chk_w.disabled = False, True
            self.sync_selected_stores[index] = False

    def execute_articles_sync(self, instance):
        if self.is_syncing_articles:
            return
        if not any(self.sync_selected_stores.values()):
            self.notify('Veuillez sélectionner au moins un magasin valide.', 'error')
            return
        if getattr(self, 'sync_articles_dialog', None):
            self.sync_articles_dialog.dismiss()
        self.is_syncing_articles = True

        loading_content = MDBoxLayout(orientation='vertical', spacing=dp(12), padding=[0, dp(4), 0, dp(4)], size_hint_y=None, adaptive_height=True)
        badge = self._ui_icon_pill('cloud-sync', (0.90, 0.95, 1, 1), (0.09, 0.44, 0.84, 1), size_dp=56, radius=28, icon_size='28sp')
        badge.pos_hint = {'center_x': 0.5}
        loading_content.add_widget(badge)
        loading_content.add_widget(MDLabel(text='Synchronisation Rapide', halign='center', font_style='H6', bold=True, theme_text_color='Primary', size_hint_y=None, height=dp(28)))

        bar_card = MDCard(orientation='vertical', size_hint=(1, None), adaptive_height=True, radius=[12], elevation=0, md_bg_color=(0.96, 0.97, 0.99, 1), line_color=(0.86, 0.89, 0.94, 1), line_width=1, padding=[dp(12), dp(12)], spacing=dp(8))
        self.lbl_sync_step = MDLabel(text='Initialisation...', theme_text_color='Primary', font_style='Caption', bold=True, halign='center', size_hint_y=None, height=dp(20))
        self.sync_progress_bar = MDProgressBar(value=0, max=100, size_hint_y=None, height=dp(8), color=(0.09, 0.44, 0.84, 1), back_color=(0.86, 0.89, 0.94, 1))
        self.lbl_sync_detail = MDLabel(text='0%', theme_text_color='Secondary', font_style='Caption', bold=True, halign='center', size_hint_y=None, height=dp(18))
        for w in (self.lbl_sync_step, self.sync_progress_bar, self.lbl_sync_detail):
            bar_card.add_widget(w)
        loading_content.add_widget(bar_card)

        self.loading_sync_dialog = MDDialog(title='', type='custom', content_cls=loading_content, auto_dismiss=False, size_hint=(0.90, None), radius=[20, 20, 20, 20], buttons=[])
        self._fit_dialog(self.loading_sync_dialog, top_pad=16, side_pad=14, bottom_pad=14, spacer_top=0)
        self.loading_sync_dialog.open()
        threading.Thread(target=self._sync_articles_worker, daemon=True).start()

    @mainthread
    def _update_sync_ui_progress(self, percent: float, step_text: str, detail_text: str = ''):
        if hasattr(self, 'sync_progress_bar'):
            self.sync_progress_bar.value = percent
            self.lbl_sync_step.text = step_text
            self.lbl_sync_detail.text = detail_text or f'{int(percent)}%'

    def _sync_articles_worker(self):
        import concurrent.futures

        session = requests.Session()
        try:
            selected_idx = [i for i in range(len(self.sync_servers_list)) if self.sync_selected_stores.get(i, False)]
            if not selected_idx:
                Clock.schedule_once(lambda dt: self.show_sync_report({}), 0)
                return

            report_data = {
                i: {'name': self.sync_servers_list[i].get('name', f'Magasin {i + 1}'), 'added': 0, 'updated': 0, 'total': 0, 'status': 'Hors ligne'}
                for i in selected_idx
            }
            self._update_sync_ui_progress(15, 'Étape 1/3 : Génération Serveur', 'Génération des codes-barres manquants...')

            def _gen_barcodes(idx):
                srv = self.sync_servers_list[idx]
                url = srv.get('_working_url')
                if url:
                    try:
                        session.post(f'{url}/api/generate_barcodes', headers=ApiClient.build_headers(srv.get('pin', '')), timeout=20, verify=False)
                    except Exception:
                        pass

            with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(selected_idx), 3)) as ex:
                list(ex.map(_gen_barcodes, selected_idx))

            self._update_sync_ui_progress(40, 'Étape 2/3 : Unification des catalogues', 'Téléchargement des catalogues...')

            def _fetch_cat(idx):
                srv = self.sync_servers_list[idx]
                url = srv.get('_working_url')
                if not url:
                    return idx, None
                hdrs = ApiClient.build_headers(srv.get('pin', ''))
                all_items = []
                seen_ids = set()
                offset = 0
                page_limit = 200
                try:
                    while True:
                        r = session.get(f'{url}/api/products?offset={offset}&limit={page_limit}', headers=hdrs, timeout=40, verify=False)
                        if r.status_code != 200:
                            if offset == 0:
                                return idx, None
                            break
                        payload = r.json()
                        total_server = int(payload.get('total', 0) or 0) if isinstance(payload, dict) else 0
                        batch = self._unwrap_product_list(payload)
                        if not batch:
                            break
                        for p in batch:
                            pid = str(p.get('id', ''))
                            if pid not in seen_ids:
                                seen_ids.add(pid)
                                all_items.append(p)
                        offset += len(batch)
                        if len(batch) < page_limit or (total_server > 0 and offset >= total_server):
                            break
                    return idx, all_items
                except Exception:
                    return (idx, all_items) if offset > 0 else (idx, None)

            with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(selected_idx), 3)) as ex:
                fetched = list(ex.map(_fetch_cat, selected_idx))

            active_idx = self.store.get('servers_config').get('active_index', 0)
            fetched.sort(key=lambda x: 0 if x[0] == active_idx else 1)

            master_by_bc = {}
            existing_bcs = set()
            connected_idx = []
            for idx, raw_data in fetched:
                if raw_data is None:
                    continue
                connected_idx.append(idx)
                report_data[idx]['status'] = 'Connecté'
                for p in self._unwrap_product_list(raw_data):
                    if ServerProtocol.is_default_product(p):
                        continue
                    bc = str(p.get('barcode', '')).strip()
                    if not bc:
                        bc = self.generate_unique_ean13(existing_bcs)
                        p['barcode'] = bc
                    existing_bcs.add(bc)
                    if bc not in master_by_bc:
                        master_by_bc[bc] = p

            self._update_sync_ui_progress(70, 'Étape 3/3 : Synchronisation des magasins', 'Mise à jour en cours...')
            master_total = len(master_by_bc)
            items_to_sync = [
                {
                    'name': str(pm.get('name', '')).strip(),
                    'barcode': str(pm.get('barcode', '')).strip(),
                    'description': str(pm.get('description', '') or ''),
                    'product_ref': str(pm.get('ref') or pm.get('product_ref') or ''),
                    'category': str(pm.get('category', '') or ''),
                    'cost': float(FinancialEngine.to_decimal(pm.get('purchase_price', 0))),
                    'price': float(FinancialEngine.to_decimal(pm.get('price', 0))),
                    'price_semi': float(FinancialEngine.to_decimal(pm.get('price_semi', 0))),
                    'price_wholesale': float(FinancialEngine.to_decimal(pm.get('price_wholesale', 0))),
                    'unit': str(pm.get('unit', '') or ''),
                    'tva': float(FinancialEngine.to_decimal(pm.get('tva', 0))),
                    'show_in_menu': int(pm.get('show_in_menu', 1)),
                }
                for pm in master_by_bc.values()
            ]

            def _push_batch(idx):
                srv = self.sync_servers_list[idx]
                url = srv.get('_working_url')
                hdrs = ApiClient.build_headers(srv.get('pin', ''))
                added, updated = 0, 0
                for start in range(0, len(items_to_sync), 200):
                    chunk = items_to_sync[start:start + 200]
                    try:
                        pr = session.post(f'{url}/api/sync_products_batch', json={'products': chunk}, headers=hdrs, timeout=60, verify=False)
                        if pr.status_code == 200:
                            rd = pr.json()
                            added += int(rd.get('added', 0))
                            updated += int(rd.get('updated', 0))
                    except Exception:
                        pass
                return idx, added, updated

            with concurrent.futures.ThreadPoolExecutor(max_workers=min(max(1, len(connected_idx)), 3)) as ex:
                for idx, add_c, upd_c in ex.map(_push_batch, connected_idx):
                    report_data[idx]['added'] = add_c
                    report_data[idx]['updated'] = upd_c
                    report_data[idx]['total'] = master_total

            self._update_sync_ui_progress(100, 'Opération terminée !', 'Tous les produits sont à jour.')
            time.sleep(0.4)
            Clock.schedule_once(lambda dt: self.show_sync_report(report_data), 0)
        except Exception as exc:
            self._update_sync_ui_progress(100, 'Erreur', str(exc)[:40])
            Clock.schedule_once(lambda dt: self.show_sync_report({}), 1.0)
        finally:
            try:
                session.close()
            except Exception:
                pass

    @mainthread
    def show_sync_report(self, report_data: dict):
        self.is_syncing_articles = False
        if getattr(self, 'loading_sync_dialog', None):
            try:
                self.loading_sync_dialog.dismiss()
            except Exception:
                pass
            self.loading_sync_dialog = None

        content = MDBoxLayout(orientation='vertical', size_hint_y=None, height=min(Window.height * 0.82, dp(600)), spacing=dp(12), padding=[0, dp(2), 0, 0])
        badge = self._ui_icon_pill('cloud-check', (0.90, 0.98, 0.92, 1), (0.04, 0.62, 0.25, 1), size_dp=56, radius=28, icon_size='28sp')
        badge.pos_hint = {'center_x': 0.5}
        content.add_widget(badge)
        content.add_widget(MDLabel(text='Mise à jour terminée', font_style='H6', bold=True, halign='center', theme_text_color='Primary', size_hint_y=None, height=dp(28)))

        scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
        list_layout = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(10), padding=[dp(2), dp(4)])
        for _, r_data in sorted(report_data.items(), key=lambda x: str(x[1].get('name', '')).lower()):
            is_off = 'Hors ligne' in r_data.get('status', '')
            store_card = MDCard(
                orientation='vertical',
                padding=[dp(14), dp(12)],
                spacing=dp(8),
                size_hint_y=None,
                height=dp(96),
                radius=[14],
                elevation=0,
                md_bg_color=(1, 0.93, 0.93, 1) if is_off else (1, 1, 1, 1),
                line_color=(0.94, 0.78, 0.78, 1) if is_off else (0.88, 0.90, 0.94, 1),
                line_width=1,
            )
            top_row = MDBoxLayout(orientation='horizontal', size_hint_y=None, height=dp(28), spacing=dp(8))
            top_row.add_widget(MDIcon(icon='store-remove' if is_off else 'store-check', theme_text_color='Custom', text_color=(0.82, 0.12, 0.12, 1) if is_off else (0.04, 0.62, 0.25, 1), font_size='22sp', size_hint_x=None, width=dp(24), pos_hint={'center_y': 0.5}))
            top_row.add_widget(MDLabel(text=self.fix_text(r_data.get('name', 'Magasin')), bold=True, font_style='Subtitle2', theme_text_color='Primary', pos_hint={'center_y': 0.5}))
            store_card.add_widget(top_row)
            if is_off:
                store_card.add_widget(MDLabel(text='Hors ligne', font_style='Subtitle2', theme_text_color='Error', halign='center'))
            else:
                stats_row = MDBoxLayout(orientation='horizontal', spacing=dp(10))
                stats_row.add_widget(MDLabel(text=f"+{r_data['added']} Nouveaux", font_style='Caption', bold=True, theme_text_color='Custom', text_color=(0.04, 0.58, 0.22, 1)))
                stats_row.add_widget(MDLabel(text=f"{r_data['updated']} Mis à jour", font_style='Caption', bold=True, theme_text_color='Custom', text_color=(0.09, 0.44, 0.84, 1), halign='right'))
                store_card.add_widget(stats_row)
            list_layout.add_widget(store_card)
        scroll.add_widget(list_layout)
        content.add_widget(scroll)

        content.add_widget(self._ui_card_btn('TERMINER', (0.09, 0.44, 0.84, 1), icon='check-circle-outline', height=48, elevation=1, on_release=lambda x: [self.sync_report_dialog.dismiss(), self.fetch_products()]))

        self.sync_report_dialog = MDDialog(title='', type='custom', content_cls=content, size_hint=(0.94, None), radius=[20, 20, 20, 20], auto_dismiss=False, buttons=[])
        self._fit_dialog(self.sync_report_dialog, top_pad=16, side_pad=14, bottom_pad=14, spacer_top=0)
        self.sync_report_dialog.open()

    def open_barcode_scanner(self, instance):
        self.temp_scanned_cart = []
        self.potential_code = None
        self.consecutive_frames = 0
        self._consensus_ts = 0.0
        self.last_scan_time = 0.0
        self._last_any_scan_time = 0.0
        self._recent_scan_times = {}
        self._frame_scan_tick = 0
        self.is_detecting_frame = False
        self.is_scanner_paused = False
        self.scanner_sound_enabled = getattr(self, 'scanner_sound_enabled', True)
        try:
            saved_zoom = float(self.store.get('scanner_config').get('zoom', 1.0)) if (self.store and self.store.exists('scanner_config')) else 1.0
            if not math.isfinite(saved_zoom) or saved_zoom < 1.0:
                saved_zoom = 1.0
        except Exception:
            saved_zoom = 1.0
        self._current_zoom = saved_zoom
        self._zoom_initialized = False
        self._zoom_ratios = []
        self._torch_active = False
        self._torch_supported = False
        self._scanner_session_id = getattr(self, '_scanner_session_id', 0) + 1
        if instance is not None:
            self.target_scan_field = None
        if not zbar_decode:
            self.notify('Erreur : librairie pyzbar manquante.', 'error')
            return
        if platform == 'android':
            from android.permissions import Permission, request_permissions
            request_permissions(
                [Permission.CAMERA],
                lambda p, g: Clock.schedule_once(lambda dt: self._launch_camera_widget(), 0.1) if (g and g[0]) else self.notify('Permission caméra refusée.', 'error'),
            )
        else:
            self._launch_camera_widget()

    def _get_retail_zbar_symbols(self):
        if hasattr(self, '_cached_zbar_symbols'):
            return self._cached_zbar_symbols
        try:
            from pyzbar.pyzbar import ZBarSymbol
            syms = []
            for name in ('EAN13', 'EAN8', 'UPCA', 'UPCE', 'CODE128', 'CODE39', 'CODE93', 'I25', 'CODABAR', 'QRCODE'):
                sym = getattr(ZBarSymbol, name, None)
                if sym is not None:
                    syms.append(sym)
            self._cached_zbar_symbols = syms if syms else None
        except Exception:
            self._cached_zbar_symbols = None
        return self._cached_zbar_symbols

    def _get_android_camera(self):
        if platform != 'android' or not getattr(self, 'camera_widget', None):
            return None
        try:
            cam_core = getattr(self.camera_widget, '_camera', None)
            if cam_core is None:
                return None
            return getattr(cam_core, '_android_camera', None) or getattr(cam_core, '_camera', None)
        except Exception:
            return None

    def _optimize_camera_params(self):
        if not getattr(self, 'scan_dialog', None) or not self.scan_dialog.parent:
            return
        acam = self._get_android_camera()
        if acam is None:
            return
        try:
            params = acam.getParameters()
            if params is None:
                return

            params_changed = False
            try:
                f_modes = params.getSupportedFocusModes()
                if f_modes is not None:
                    modes_list = [str(m) for m in f_modes.toArray()]
                    cur_focus = str(params.getFocusMode() or '')
                    if 'continuous-picture' in modes_list and cur_focus != 'continuous-picture':
                        params.setFocusMode('continuous-picture')
                        params_changed = True
                    elif 'continuous-video' in modes_list and cur_focus not in ('continuous-picture', 'continuous-video'):
                        params.setFocusMode('continuous-video')
                        params_changed = True
                    elif 'auto' in modes_list and not cur_focus:
                        params.setFocusMode('auto')
                        params_changed = True
            except Exception:
                pass

            try:
                if params.isZoomSupported():
                    ratios_raw = params.getZoomRatios()
                    if ratios_raw is not None:
                        self._zoom_ratios = [int(r) for r in ratios_raw.toArray()]
                    else:
                        self._zoom_ratios = []
                    max_ratio = max(self._zoom_ratios) if self._zoom_ratios else 100
                    if not self._zoom_initialized:
                        self._zoom_initialized = True
                        if self._current_zoom > 1.0 and self._zoom_ratios and max_ratio >= 150:
                            z_clamped = min(self._current_zoom, max_ratio / 100.0)
                            self._current_zoom = z_clamped
                            target_hundred = int(round(z_clamped * 100))
                            best_idx = 0
                            best_diff = 999999
                            for idx, r_val in enumerate(self._zoom_ratios):
                                d = abs(r_val - target_hundred)
                                if d < best_diff:
                                    best_diff = d
                                    best_idx = idx
                            params.setZoom(best_idx)
                            params_changed = True
                        elif max_ratio < 150:
                            self._current_zoom = 1.0
                    if getattr(self, 'btn_scan_zoom', None):
                        if self._zoom_ratios and max_ratio >= 150:
                            self.btn_scan_zoom.opacity = 1
                            self.btn_scan_zoom.disabled = False
                            z_val = self._current_zoom
                            self.btn_scan_zoom.text = f'{int(z_val)}x' if float(z_val).is_integer() else f'{z_val:.1f}x'
                            self.btn_scan_zoom.md_bg_color = (0.15, 0.45, 0.85, 0.85) if z_val > 1.0 else (0.15, 0.15, 0.18, 0.75)
                        else:
                            self.btn_scan_zoom.opacity = 0
                            self.btn_scan_zoom.disabled = True
                elif getattr(self, 'btn_scan_zoom', None):
                    self.btn_scan_zoom.opacity = 0
                    self.btn_scan_zoom.disabled = True
            except Exception:
                pass

            try:
                fl_modes = params.getSupportedFlashModes()
                fl_list = [str(m) for m in fl_modes.toArray()] if fl_modes is not None else []
                self._torch_supported = 'torch' in fl_list
                if getattr(self, 'btn_scan_torch', None):
                    self.btn_scan_torch.opacity = 1 if self._torch_supported else 0
                    self.btn_scan_torch.disabled = not self._torch_supported
            except Exception:
                pass

            if params_changed:
                acam.setParameters(params)
        except Exception:
            pass

    def _trigger_tap_to_focus(self, touch_pos):
        if getattr(self, 'is_scanner_paused', False):
            return
        if getattr(self, '_focus_ring_line', None) and getattr(self, '_focus_ring_color', None):
            self._focus_ring_line.circle = (touch_pos[0], touch_pos[1], dp(26))
            self._focus_ring_color.a = 1.0
            if getattr(self, '_focus_ring_ev', None):
                self._focus_ring_ev.cancel()
            self._focus_ring_ev = Clock.schedule_once(
                lambda dt: setattr(self._focus_ring_color, 'a', 0.0) if getattr(self, '_focus_ring_color', None) else None,
                0.55,
            )

        acam = self._get_android_camera()
        if acam is None:
            return
        try:
            params = acam.getParameters()
            if params is None:
                return
            f_modes = params.getSupportedFocusModes()
            modes_list = [str(m) for m in f_modes.toArray()] if f_modes is not None else []
            if 'auto' in modes_list:
                params.setFocusMode('auto')
                acam.setParameters(params)
            acam.autoFocus(None)

            def _restore_cont(dt):
                c_obj = self._get_android_camera()
                if c_obj is None:
                    return
                try:
                    p2 = c_obj.getParameters()
                    fm2 = p2.getSupportedFocusModes()
                    ml2 = [str(m) for m in fm2.toArray()] if fm2 is not None else []
                    if 'continuous-picture' in ml2:
                        p2.setFocusMode('continuous-picture')
                        c_obj.setParameters(p2)
                except Exception:
                    pass

            Clock.schedule_once(_restore_cont, 0.65)
        except Exception:
            pass

    def _toggle_camera_zoom(self, instance=None):
        acam = self._get_android_camera()
        if acam is None or not getattr(self, '_zoom_ratios', None):
            return
        try:
            params = acam.getParameters()
            if params is None or not params.isZoomSupported():
                return
            max_ratio = max(self._zoom_ratios)
            if self._current_zoom < 1.4:
                target = min(1.5, max_ratio / 100.0)
            elif self._current_zoom < 1.9 and max_ratio >= 200:
                target = 2.0
            elif self._current_zoom < 2.8 and max_ratio >= 300:
                target = 3.0
            else:
                target = 1.0

            target_hundred = int(round(target * 100))
            best_idx = 0
            best_diff = 999999
            for idx, r_val in enumerate(self._zoom_ratios):
                d = abs(r_val - target_hundred)
                if d < best_diff:
                    best_diff = d
                    best_idx = idx

            params.setZoom(best_idx)
            acam.setParameters(params)
            self._current_zoom = target
            if self.store:
                self.store.put('scanner_config', zoom=float(target))
            if getattr(self, 'btn_scan_zoom', None):
                self.btn_scan_zoom.text = f'{int(target)}x' if float(target).is_integer() else f'{target:.1f}x'
                self.btn_scan_zoom.md_bg_color = (0.15, 0.45, 0.85, 0.85) if target > 1.0 else (0.15, 0.15, 0.18, 0.75)
        except Exception:
            pass

    def _toggle_camera_torch(self, instance=None):
        if not getattr(self, '_torch_supported', False):
            self.notify('Flash non disponible', 'warning')
            return
        acam = self._get_android_camera()
        if acam is None:
            return
        try:
            params = acam.getParameters()
            if params is None:
                return
            self._torch_active = not getattr(self, '_torch_active', False)
            params.setFlashMode('torch' if self._torch_active else 'off')
            acam.setParameters(params)
            if getattr(self, 'btn_scan_torch', None):
                self.btn_scan_torch.icon = 'flashlight' if self._torch_active else 'flashlight-off'
                self.btn_scan_torch.md_bg_color = (0.95, 0.65, 0.05, 0.9) if self._torch_active else (0.15, 0.15, 0.18, 0.75)
        except Exception:
            self._torch_active = False
            self.notify('Flash non disponible', 'warning')

    def _toggle_scanner_sound(self, instance=None):
        self.scanner_sound_enabled = not getattr(self, 'scanner_sound_enabled', True)
        if getattr(self, 'btn_scan_sound', None):
            self.btn_scan_sound.icon = 'volume-high' if self.scanner_sound_enabled else 'volume-off'
            self.btn_scan_sound.md_bg_color = (0.15, 0.45, 0.85, 0.85) if self.scanner_sound_enabled else (0.15, 0.15, 0.18, 0.75)

    def _toggle_camera_pause(self, instance=None):
        if not getattr(self, 'camera_widget', None):
            return
        self.is_scanner_paused = not getattr(self, 'is_scanner_paused', False)
        if self.is_scanner_paused:
            if getattr(self, '_torch_active', False):
                self._toggle_camera_torch()
            self.camera_widget.play = False
            self.potential_code = None
            self.consecutive_frames = 0
            if getattr(self, 'btn_scan_pause', None):
                self.btn_scan_pause.icon = 'play'
                self.btn_scan_pause.md_bg_color = (0.05, 0.65, 0.35, 0.9)
            if getattr(self, '_laser_color', None):
                self._laser_color.a = 0.0
        else:
            self.scanner_start_time = time.time()
            self.camera_widget.play = True
            self._zoom_initialized = False
            if getattr(self, 'btn_scan_pause', None):
                self.btn_scan_pause.icon = 'pause'
                self.btn_scan_pause.md_bg_color = (0.15, 0.15, 0.18, 0.75)
            if getattr(self, '_laser_color', None):
                self._laser_color.a = 0.95
            Clock.schedule_once(lambda dt: self._optimize_camera_params(), 0.4)

    def _update_camera_preview_layout(self, *args):
        preview_clip = getattr(self, 'preview_clip_ref', None)
        cam_wgt = getattr(self, 'camera_widget', None)
        if not preview_clip or not cam_wgt:
            return
        area_w, area_h = preview_clip.size
        if area_w <= 1 or area_h <= 1:
            return
        tex = getattr(cam_wgt, 'texture', None)
        if tex and tex.size[0] > 0 and tex.size[1] > 0:
            cam_w, cam_h = float(tex.size[0]), float(tex.size[1])
        else:
            res = getattr(cam_wgt, 'resolution', (640, 480))
            cam_w, cam_h = float(res[0]), float(res[1])

        is_android = platform == 'android'
        upright_ratio = (cam_h / cam_w) if is_android else (cam_w / cam_h)
        area_ratio = area_w / area_h
        if area_ratio > upright_ratio:
            disp_w = area_w
            disp_h = area_w / upright_ratio
        else:
            disp_h = area_h
            disp_w = area_h * upright_ratio

        cam_wgt.size_hint = (None, None)
        cam_wgt.size = (disp_h, disp_w) if is_android else (disp_w, disp_h)
        cam_wgt.center = preview_clip.center
        if getattr(self, 'rotation', None):
            self.rotation.origin = cam_wgt.center

    def _launch_camera_widget(self):
        from kivy.graphics import Color, Line, Rectangle
        from kivy.uix.stencilview import StencilView
        self.scanner_start_time = time.time()
        self._laser_phase = 0.0
        self._laser_dir = 1.0
        try:
            self.camera_widget = Camera(play=True, index=0, resolution=(640, 480), allow_stretch=True, keep_ratio=False)
            with self.camera_widget.canvas.before:
                PushMatrix()
                self.rotation = Rotate(angle=-90 if platform == 'android' else 0, origin=self.camera_widget.center)
            with self.camera_widget.canvas.after:
                PopMatrix()
            self.camera_widget.bind(
                center=lambda i, v: setattr(self.rotation, 'origin', i.center) if getattr(self, 'rotation', None) else None,
                texture=self._update_camera_preview_layout,
            )
        except Exception:
            self.notify('Erreur initialisation caméra.', 'error')
            return

        is_single = getattr(self, 'target_scan_field', None) is not None
        root = MDBoxLayout(orientation='vertical')
        cam_area = MDFloatLayout(size_hint_y=1.0 if is_single else 0.48)
        self.cam_area_ref = cam_area

        preview_clip = StencilView(size_hint=(1, 1), pos_hint={'x': 0, 'y': 0})
        self.preview_clip_ref = preview_clip
        preview_clip.add_widget(self.camera_widget)
        preview_clip.bind(pos=self._update_camera_preview_layout, size=self._update_camera_preview_layout)
        cam_area.add_widget(preview_clip)

        with cam_area.canvas.after:
            self._scan_box_color = Color(0.20, 0.83, 0.60, 0.92)
            self._scan_box_line = Line(rounded_rectangle=(0, 0, 100, 100, dp(10)), width=dp(2.2))
            self._laser_color = Color(0.94, 0.27, 0.27, 0.95)
            self._laser_rect = Rectangle(pos=(0, 0), size=(100, dp(2)))
            self._focus_ring_color = Color(0.98, 0.75, 0.14, 0.0)
            self._focus_ring_line = Line(circle=(0, 0, dp(26)), width=dp(2))

        cam_area.bind(pos=self._update_scan_overlay_geometry, size=self._update_scan_overlay_geometry)

        def _on_cam_touch(inst, touch):
            if not inst.collide_point(*touch.pos):
                return False
            for ctrl in (
                getattr(self, 'btn_scan_close', None),
                getattr(self, 'btn_scan_sound', None),
                getattr(self, 'btn_scan_zoom', None),
                getattr(self, 'btn_scan_torch', None),
                getattr(self, 'btn_scan_pause', None),
            ):
                if ctrl and not ctrl.disabled and ctrl.opacity > 0 and ctrl.collide_point(*touch.pos):
                    return False
            self._trigger_tap_to_focus(touch.pos)
            return True

        cam_area.bind(on_touch_down=_on_cam_touch)

        self.btn_scan_close = MDIconButton(
            icon='close', icon_size='28sp',
            md_bg_color=(0.8, 0.15, 0.15, 0.85), theme_text_color='Custom', text_color=(1, 1, 1, 1),
            pos_hint={'top': 0.96, 'right': 0.97}, on_release=self.close_barcode_scanner,
        )
        self.btn_scan_sound = MDIconButton(
            icon='volume-high' if self.scanner_sound_enabled else 'volume-off', icon_size='24sp',
            md_bg_color=(0.15, 0.45, 0.85, 0.85) if self.scanner_sound_enabled else (0.15, 0.15, 0.18, 0.75),
            theme_text_color='Custom', text_color=(1, 1, 1, 1),
            pos_hint={'top': 0.96, 'x': 0.03}, on_release=self._toggle_scanner_sound,
        )
        self.btn_scan_pause = MDIconButton(
            icon='pause', icon_size='24sp',
            md_bg_color=(0.15, 0.15, 0.18, 0.75), theme_text_color='Custom', text_color=(1, 1, 1, 1),
            pos_hint={'y': 0.04, 'right': 0.97}, on_release=self._toggle_camera_pause,
        )
        self.btn_scan_torch = MDIconButton(
            icon='flashlight-off', icon_size='24sp',
            md_bg_color=(0.15, 0.15, 0.18, 0.75), theme_text_color='Custom', text_color=(1, 1, 1, 1),
            pos_hint={'y': 0.04, 'x': 0.03}, opacity=0, disabled=True, on_release=self._toggle_camera_torch,
        )
        self.btn_scan_zoom = MDRaisedButton(
            text='1x', font_size='14sp', elevation=0,
            md_bg_color=(0.15, 0.15, 0.18, 0.75), text_color=(1, 1, 1, 1),
            size_hint=(None, None), size=(dp(56), dp(40)),
            pos_hint={'y': 0.04, 'center_x': 0.5}, opacity=0, disabled=True, on_release=self._toggle_camera_zoom,
        )
        cam_area.add_widget(self.btn_scan_close)
        cam_area.add_widget(self.btn_scan_sound)
        cam_area.add_widget(self.btn_scan_pause)
        cam_area.add_widget(self.btn_scan_torch)
        cam_area.add_widget(self.btn_scan_zoom)
        root.add_widget(cam_area)

        manual_bar = MDCard(orientation='horizontal', size_hint_y=None, height=dp(58), padding=[dp(10), dp(4)], spacing=dp(8), radius=[0], elevation=0, md_bg_color=(0.97, 0.98, 0.99, 1))
        self.scan_manual_field = MDTextField(hint_text='Saisir le code-barres...', mode='rectangle', multiline=False, size_hint_x=0.75, font_size='16sp', pos_hint={'center_y': 0.5})
        self.scan_manual_field.bind(on_text_validate=lambda x: self._handle_manual_scan_submit())
        manual_btn = MDRaisedButton(text='OK', size_hint_x=0.25, size_hint_y=None, height=dp(44), md_bg_color=(0.1, 0.45, 0.85, 1), text_color=(1, 1, 1, 1), pos_hint={'center_y': 0.5}, on_release=lambda x: self._handle_manual_scan_submit())
        manual_bar.add_widget(self.scan_manual_field)
        manual_bar.add_widget(manual_btn)
        root.add_widget(manual_bar)

        if not is_single:
            box = MDCard(orientation='vertical', size_hint_y=0.52, radius=[16, 16, 0, 0], md_bg_color=(1, 1, 1, 1), elevation=0)
            hdr = MDBoxLayout(size_hint_y=None, height=dp(36), padding=[dp(16), 0])
            self.lbl_scan_count = MDLabel(text='Articles scannés : 0', bold=True, theme_text_color='Primary')
            hdr.add_widget(self.lbl_scan_count)
            box.add_widget(hdr)
            scr = MDScrollView()
            self.scan_list_widget = MDList()
            scr.add_widget(self.scan_list_widget)
            box.add_widget(scr)
            box.add_widget(MDRaisedButton(text='TERMINER', font_size='18sp', size_hint=(1, None), height=dp(52), md_bg_color=(0, 0.7, 0.2, 1), elevation=0, on_release=self.finish_continuous_scan))
            root.add_widget(box)

        self.scan_dialog = ModalView(size_hint=(1, 1), auto_dismiss=False, background_color=(0, 0, 0, 1))
        self.scan_dialog.add_widget(root)
        self.scan_dialog.open()
        Clock.schedule_once(lambda dt: [self._update_camera_preview_layout(), self._update_scan_overlay_geometry()], 0.05)
        Clock.schedule_once(lambda dt: [self._update_camera_preview_layout(), self._optimize_camera_params()], 0.45)
        Clock.schedule_once(lambda dt: [self._update_camera_preview_layout(), self._optimize_camera_params()], 1.00)
        self._laser_ev = Clock.schedule_interval(self._animate_laser_step, 1.0 / 30.0)
        self.scan_event = Clock.schedule_interval(self.detect_barcode_frame, 1.0 / 20.0)

    def _update_scan_overlay_geometry(self, *args):
        cam_area = getattr(self, 'cam_area_ref', None)
        if not cam_area or not getattr(self, '_scan_box_line', None):
            return
        x, y = cam_area.pos
        w, h = cam_area.size
        box_w = max(dp(40), w * 0.84)
        box_h = min(max(dp(40), h * 0.58), dp(260))
        box_x = x + (w - box_w) / 2.0
        box_y = y + (h - box_h) / 2.0
        self._scan_box_rect = (box_x, box_y, box_w, box_h)
        self._scan_box_line.rounded_rectangle = (box_x, box_y, box_w, box_h, dp(10))
        if getattr(self, '_laser_rect', None):
            ly = box_y + dp(8) + max(0.0, (box_h - dp(16))) * getattr(self, '_laser_phase', 0.5)
            self._laser_rect.pos = (box_x + dp(8), ly)
            self._laser_rect.size = (max(dp(10), box_w - dp(16)), dp(2))

    def _animate_laser_step(self, dt):
        if getattr(self, 'is_scanner_paused', False) or not getattr(self, '_laser_rect', None):
            return
        rect = getattr(self, '_scan_box_rect', None)
        if not rect:
            return
        box_x, box_y, box_w, box_h = rect
        step = dt * 1.25 * getattr(self, '_laser_dir', 1.0)
        phase = getattr(self, '_laser_phase', 0.0) + step
        if phase >= 1.0:
            phase = 1.0
            self._laser_dir = -1.0
        elif phase <= 0.0:
            phase = 0.0
            self._laser_dir = 1.0
        self._laser_phase = phase
        ly = box_y + dp(8) + max(0.0, (box_h - dp(16))) * phase
        self._laser_rect.pos = (box_x + dp(8), ly)
        self._laser_rect.size = (max(dp(10), box_w - dp(16)), dp(2))

    def _flash_scan_frame(self, is_success: bool):
        if not getattr(self, '_scan_box_color', None):
            return
        if getattr(self, '_flash_reset_ev', None):
            self._flash_reset_ev.cancel()
        self._scan_box_color.rgba = (0.06, 0.72, 0.50, 1.0) if is_success else (0.94, 0.27, 0.27, 1.0)
        self._flash_reset_ev = Clock.schedule_once(
            lambda dt: setattr(self._scan_box_color, 'rgba', (0.20, 0.83, 0.60, 0.92)) if getattr(self, '_scan_box_color', None) else None,
            0.46,
        )

    def close_barcode_scanner(self, *args):
        self._scanner_session_id = getattr(self, '_scanner_session_id', 0) + 1
        for ev_attr in ('scan_event', '_laser_ev', '_flash_reset_ev', '_focus_ring_ev'):
            ev = getattr(self, ev_attr, None)
            if ev is not None:
                ev.cancel()
                setattr(self, ev_attr, None)
        if getattr(self, '_torch_active', False):
            acam = self._get_android_camera()
            if acam is not None:
                try:
                    params = acam.getParameters()
                    if params is not None:
                        params.setFlashMode('off')
                        acam.setParameters(params)
                except Exception:
                    pass
            self._torch_active = False
        if getattr(self, 'camera_widget', None):
            try:
                self.camera_widget.play = False
                cam_core = getattr(self.camera_widget, '_camera', None)
                if cam_core is not None:
                    if hasattr(cam_core, 'stop'):
                        cam_core.stop()
                    acam = getattr(cam_core, '_android_camera', None) or getattr(cam_core, '_camera', None)
                    if acam is not None:
                        try:
                            acam.release()
                        except Exception:
                            pass
                        if hasattr(cam_core, '_android_camera'):
                            cam_core._android_camera = None
                        if hasattr(cam_core, '_camera'):
                            cam_core._camera = None
            except Exception:
                pass
            self.camera_widget = None
        if getattr(self, 'scan_dialog', None):
            self.scan_dialog.dismiss()
            self.scan_dialog = None
        self.cam_area_ref = None
        self.preview_clip_ref = None
        self._scan_box_color = None
        self._scan_box_line = None
        self._laser_color = None
        self._laser_rect = None
        self._focus_ring_color = None
        self._focus_ring_line = None
        self.is_detecting_frame = False
        self.is_scanner_paused = False
        self.temp_scanned_cart = []
        self.target_scan_field = None

    def detect_barcode_frame(self, dt):
        if not getattr(self, 'scan_dialog', None) or not self.scan_dialog.parent:
            return
        if getattr(self, 'is_scanner_paused', False) or getattr(self, 'is_detecting_frame', False):
            return
        if not getattr(self, 'camera_widget', None) or not self.camera_widget.texture:
            return
        if time.time() - getattr(self, 'scanner_start_time', 0) < 0.8:
            return
        try:
            tex = self.camera_widget.texture
            raw_pixels = bytes(tex.pixels)
            tex_size = tuple(tex.size)
            color_fmt = str(getattr(tex, 'colorfmt', 'rgba') or 'rgba').upper()
            if not raw_pixels or tex_size[0] <= 0 or tex_size[1] <= 0:
                return
            self.is_detecting_frame = True
            sid = getattr(self, '_scanner_session_id', 0)
            threading.Thread(
                target=self._decode_frame_worker,
                args=(raw_pixels, tex_size, color_fmt, sid),
                daemon=True,
            ).start()
        except Exception:
            self.is_detecting_frame = False

    def _detect_frame_target(self, img: Image.Image) -> tuple:
        vw, vh = img.size
        self._frame_scan_tick = getattr(self, '_frame_scan_tick', 0) + 1
        if vw < 400 or vh < 300 or (self._frame_scan_tick % 4 == 0):
            return img, False
        sx = int(vw * 0.02)
        sy = int(vh * 0.16)
        ex = max(sx + 160, int(vw * 0.98))
        ey = max(sy + 120, int(vh * 0.84))
        return img.crop((sx, sy, min(vw, ex), min(vh, ey))), True

    def _pick_best_detected_code(self, bcs, is_roi: bool, surf_w: int, surf_h: int):
        if not bcs:
            return None
        center_x = surf_w / 2.0
        center_y = surf_h / 2.0
        best = None
        best_dist = float('inf')

        for b in bcs:
            raw_data = getattr(b, 'data', None)
            if not raw_data:
                continue
            fmt_str = str(getattr(b, 'type', '') or '').lower()
            is_qr = 'qr' in fmt_str
            rect = getattr(b, 'rect', None)
            if rect and rect.width > 0 and rect.height > 0:
                if rect.width < 20 or rect.height < 10:
                    continue
                if is_roi and not is_qr and surf_w > 0 and surf_h > 0:
                    if rect.left < 4 or rect.top < 4 or (rect.left + rect.width) > (surf_w - 4) or (rect.top + rect.height) > (surf_h - 4):
                        continue
                bx = rect.left + rect.width / 2.0
                by = rect.top + rect.height / 2.0
                dist = math.hypot(bx - center_x, by - center_y)
                if dist < best_dist:
                    best_dist = dist
                    best = b
            elif best is None:
                best = b

        if best is None:
            return None
        code_str = best.data.decode('utf-8', errors='ignore').strip()
        fmt_str = str(getattr(best, 'type', '') or '')
        return (code_str, fmt_str) if code_str else None

    def _decode_frame_worker(self, raw_pixels: bytes, tex_size: tuple, color_fmt: str, session_id: int):
        try:
            if session_id != getattr(self, '_scanner_session_id', 0):
                return
            mode = 'RGB' if color_fmt == 'RGB' else 'RGBA'
            img = Image.frombytes(mode=mode, size=tex_size, data=raw_pixels).convert('L')
            if platform == 'android':
                img = img.transpose(Image.ROTATE_270)
            target_img, is_roi = self._detect_frame_target(img)
            symbols = self._get_retail_zbar_symbols()
            bcs = zbar_decode(target_img, symbols=symbols) if symbols else zbar_decode(target_img)
            picked = self._pick_best_detected_code(bcs, is_roi, target_img.size[0], target_img.size[1])
            if not picked and session_id == getattr(self, '_scanner_session_id', 0):
                try:
                    from pyzbar.pyzbar import ZBarSymbol
                    qr_syms = [ZBarSymbol.QRCODE] if hasattr(ZBarSymbol, 'QRCODE') else symbols
                except Exception:
                    qr_syms = symbols
                flipped_img = target_img.transpose(Image.FLIP_LEFT_RIGHT)
                qr_candidates = [flipped_img]
                try:
                    from PIL import ImageOps
                    tick = getattr(self, '_frame_scan_tick', 0)
                    if tick % 2 == 0:
                        qr_candidates.append(ImageOps.autocontrast(target_img, cutoff=2))
                    else:
                        qr_candidates.append(ImageOps.autocontrast(flipped_img, cutoff=2))
                    if tick % 4 == 2:
                        qr_candidates.append(ImageOps.invert(target_img))
                    elif tick % 4 == 3:
                        qr_candidates.append(ImageOps.invert(flipped_img))
                except Exception:
                    pass
                for cand in qr_candidates:
                    if session_id != getattr(self, '_scanner_session_id', 0):
                        return
                    qr_bcs = zbar_decode(cand, symbols=qr_syms) if qr_syms else zbar_decode(cand)
                    picked = self._pick_best_detected_code(qr_bcs, False, cand.size[0], cand.size[1])
                    if picked:
                        break
            if picked and session_id == getattr(self, '_scanner_session_id', 0):
                code_str, fmt_str = picked
                Clock.schedule_once(lambda dt, c=code_str, f=fmt_str, sid=session_id: self._on_barcode_detected(c, f, sid), 0)
        except Exception:
            pass
        finally:
            self.is_detecting_frame = False

    def _evaluate_retail_code(self, code: str, format_str: str) -> dict:
        if not code:
            return {'valid': False, 'checksum_ok': False, 'is_qr': False, 'is_weak_1d': False}
        fmt = str(format_str or '').lower()
        if 'qr' in fmt:
            return {'valid': 1 <= len(code) <= 1024, 'checksum_ok': True, 'is_qr': True, 'is_weak_1d': False}
        if len(code) < 2 or len(code) > 64:
            return {'valid': False, 'checksum_ok': False, 'is_qr': False, 'is_weak_1d': False}
        if fmt in ('upce', 'upc_e', 'upc-e'):
            return {'valid': code.isdigit() and len(code) in (6, 8), 'checksum_ok': False, 'is_qr': False, 'is_weak_1d': False}

        is_weak_1d = any(k in fmt for k in ('i25', 'itf', 'codabar', 'code39', 'code_39'))
        if code.isdigit() and len(code) in (8, 12, 13, 14):
            digits = [int(ch) for ch in code]
            check = digits[-1]
            total = 0
            pos_from_right = 1
            for i in range(len(digits) - 2, -1, -1):
                total += digits[i] * (3 if pos_from_right % 2 == 1 else 1)
                pos_from_right += 1
            expected = (10 - (total % 10)) % 10
            matched = check == expected
            if 'ean' in fmt or 'upc' in fmt:
                return {'valid': matched, 'checksum_ok': matched, 'is_qr': False, 'is_weak_1d': False}
            return {'valid': True, 'checksum_ok': matched and len(code) in (8, 12, 13), 'is_qr': False, 'is_weak_1d': is_weak_1d}
        return {'valid': True, 'checksum_ok': False, 'is_qr': False, 'is_weak_1d': is_weak_1d}

    def _on_barcode_detected(self, raw_code: str, format_str: str, session_id: int):
        if session_id != getattr(self, '_scanner_session_id', 0):
            return
        if not getattr(self, 'scan_dialog', None) or not self.scan_dialog.parent:
            return
        if getattr(self, 'is_scanner_paused', False):
            return

        clean_code = re.sub(r'[\r\n\t\x00-\x1f\x7f]', '', str(raw_code or '')).strip()
        if not clean_code:
            return

        check = self._evaluate_retail_code(clean_code, format_str)
        if not check['valid']:
            return

        now = time.time()
        if clean_code == getattr(self, 'potential_code', None) and (now - getattr(self, '_consensus_ts', 0.0)) <= 0.95:
            self.consecutive_frames = getattr(self, 'consecutive_frames', 0) + 1
        else:
            self.potential_code = clean_code
            self.consecutive_frames = 1
        self._consensus_ts = now

        required_hits = 3
        if check['is_qr']:
            required_hits = 2
        elif check['is_weak_1d'] or (not check['checksum_ok'] and len(clean_code) <= 5):
            required_hits = 4
        if self.consecutive_frames < required_hits:
            return

        cooldown = 1.5
        recent_map = getattr(self, '_recent_scan_times', {})
        last_code_ts = recent_map.get(clean_code, 0.0)
        if (clean_code == getattr(self, '_last_scanned_code', '') and (now - getattr(self, 'last_scan_time', 0.0)) < cooldown) or (now - last_code_ts) < cooldown:
            return
        if (now - getattr(self, '_last_any_scan_time', 0.0)) < 0.4:
            return

        self._last_scanned_code = clean_code
        self.last_scan_time = now
        self._last_any_scan_time = now
        recent_map[clean_code] = now
        if len(recent_map) > 100:
            for k in [k for k, v in recent_map.items() if (now - v) > 10.0]:
                del recent_map[k]
        self._recent_scan_times = recent_map
        self.potential_code = None
        self.consecutive_frames = 0

        self.process_continuous_scan(clean_code)

    def _handle_manual_scan_submit(self):
        if not getattr(self, 'scan_manual_field', None):
            return
        code = re.sub(r'[\r\n\t\x00-\x1f\x7f]', '', str(self.scan_manual_field.text or '')).strip()
        if not code:
            return
        self.scan_manual_field.text = ''
        self.scan_manual_field.focus = False
        self.process_continuous_scan(code)

    def process_continuous_scan(self, code: str):
        if not getattr(self, 'scan_dialog', None) or not self.scan_dialog.parent:
            return
        if self.current_mode in ('remote_transfer_out', 'remote_transfer_in', 'remote_return_client', 'remote_return_supplier'):
            if not getattr(self, 'is_remote_live_data', False):
                self._flash_scan_frame(False)
                if getattr(self, 'scanner_sound_enabled', True):
                    self.play_sound('error')
                self.notify('Action bloquée : attente de la synchronisation.', 'error')
                return

        sound_on = getattr(self, 'scanner_sound_enabled', True)
        if getattr(self, 'target_scan_field', None) is not None:
            self.target_scan_field.text = code
            self._flash_scan_frame(True)
            if sound_on:
                self.play_sound('success')
            self.close_barcode_scanner()
            return

        base_list = self.all_products_raw
        if self.current_mode in ('remote_transfer_out', 'remote_transfer_in', 'remote_return_client', 'remote_return_supplier'):
            if self.current_mode in ('remote_transfer_in', 'remote_return_client'):
                base_list = getattr(self, 'remote_filtered_products_in', [])
            else:
                base_list = getattr(self, 'remote_filtered_products_out', [])

        prod = next((p for p in base_list if str(p.get('barcode', '')).strip() == code), None)
        if not prod:
            self._flash_scan_frame(False)
            if sound_on:
                self.play_sound('error')
            if self.current_mode in ('remote_transfer_out', 'remote_transfer_in'):
                self.notify("Produit introuvable ou incompatible avec l'autre magasin.", 'error')
            else:
                self.notify(f'Code-barres introuvable : {code}', 'error')
            return

        hide_unlimited_modes = (
            'request_stock',
            'transfer',
            'purchase',
            'invoice_purchase',
            'order_purchase',
            'return_purchase',
            'stock_in',
            'stock_out',
            'remote_transfer_out',
            'remote_transfer_in',
            'remote_return_client',
            'remote_return_supplier',
        )
        hide_unlimited = (
            self.current_mode in hide_unlimited_modes
            or (self.user_sales_mode == LOC_TRUCK and self.current_mode == 'return_sale')
        )
        if hide_unlimited:
            s_context = FinancialEngine.to_decimal(prod.get('stock', 0))
            s_store = FinancialEngine.to_decimal(prod.get('stock_store', s_context))
            s_wh = FinancialEngine.to_decimal(prod.get('stock_warehouse', 0))
            if (
                s_context <= UNLIMITED_STOCK_THRESHOLD
                or s_store <= UNLIMITED_STOCK_THRESHOLD
                or s_wh <= UNLIMITED_STOCK_THRESHOLD
            ):
                self._flash_scan_frame(False)
                if sound_on:
                    self.play_sound('error')
                self.notify('Produit illimité non autorisé dans ce mode.', 'error')
                return

        if any(str(it['id']) == str(prod['id']) for it in self.temp_scanned_cart):
            self._flash_scan_frame(False)
            if sound_on:
                self.play_sound('duplicate')
            self.notify(f"Déjà scanné : {self.fix_text(prod.get('name', 'Article'))}", 'warning')
            return

        stock_check = self._check_stock_availability(prod, Decimal('1'))
        if not stock_check['allowed']:
            self._flash_scan_frame(False)
            if sound_on:
                self.play_sound('error')
            avail_s = FinancialEngine.format_qty(stock_check['available'])
            self.notify(f"Stock insuffisant ({avail_s}) : {self.fix_text(prod.get('name', 'Article'))}", 'error')
            return

        self.temp_scanned_cart.append(prod)
        self._refresh_scan_list_ui()
        self._flash_scan_frame(True)
        if sound_on:
            self.play_sound('success')

    def _refresh_scan_list_ui(self):
        self.scan_list_widget.clear_widgets()
        self.lbl_scan_count.text = f'Articles scannés : {len(self.temp_scanned_cart)}'
        hide_price_ui = self.current_mode in ('transfer', 'request_stock', 'stock_in', 'stock_out', 'order_purchase')
        for prod in reversed(self.temp_scanned_cart):
            raw_name = self.fix_text(prod.get('name', 'Inconnu'))
            ref_txt = str(prod.get('ref') or prod.get('product_ref') or '').strip()
            display_txt = f'{raw_name} (Réf : {self.fix_text(ref_txt)})' if ref_txt else raw_name
            if hide_price_ui:
                s_val = FinancialEngine.to_decimal(prod.get('stock_store', prod.get('stock', 0)))
                sub_txt = f'Stock : {FinancialEngine.format_qty(s_val)}'
            else:
                final_price = self._resolve_unit_price(prod, self.current_mode)
                sub_txt = f'Prix : {FinancialEngine.format_money(final_price)}'

            card = MDCard(orientation='horizontal', size_hint_y=None, height=dp(72), padding=[dp(15), 0, 0, 0], radius=[0], elevation=0, md_bg_color=(1, 1, 1, 1))
            t_box = MDBoxLayout(orientation='vertical', pos_hint={'center_y': 0.5}, adaptive_height=True, spacing=dp(4))
            t_box.add_widget(MDLabel(text=display_txt, font_style='Subtitle1', theme_text_color='Primary', max_lines=2, halign='left', adaptive_height=True))
            t_box.add_widget(MDLabel(text=sub_txt, font_style='Caption', theme_text_color='Secondary', bold=True, halign='left', adaptive_height=True))
            card.add_widget(t_box)
            card.add_widget(MDIconButton(icon='delete', theme_text_color='Custom', text_color=(0.9, 0, 0, 1), pos_hint={'center_y': 0.5}, icon_size='24sp', on_release=lambda x, p=prod: self.remove_temp_item(p)))
            self.scan_list_widget.add_widget(card)
            self.scan_list_widget.add_widget(MDSeparator(height=dp(1), color=(0.95, 0.95, 0.95, 1)))

    def remove_temp_item(self, product_to_remove: dict):
        if product_to_remove in self.temp_scanned_cart:
            self.temp_scanned_cart.remove(product_to_remove)
            self._refresh_scan_list_ui()

    def finish_continuous_scan(self, instance):
        items_to_add = list(self.temp_scanned_cart)
        self.close_barcode_scanner()
        added = 0
        for prod in items_to_add:
            if self.add_scanned_item_to_cart(prod):
                added += 1
        if added > 0:
            self._hide_cart_products_from_rv()
            self.notify(f'{added} article(s) ajouté(s) au panier', 'success')

    def add_scanned_item_to_cart(self, product: dict) -> bool:
        stock_check = self._check_stock_availability(product, Decimal('1'))
        if not stock_check['allowed']:
            self.play_sound('error')
            self.show_stock_insufficient_dialog(
                product.get('name', 'Article'),
                stock_check['available'],
                stock_check['requested'],
                location_label=stock_check.get('location_label'),
                depot_qty=stock_check.get('depot_qty'),
            )
            return False

        final_price = self._resolve_unit_price(product, self.current_mode)
        existing = next(
            (
                it for it in self.cart
                if str(it['id']) == str(product['id']) and not it.get('is_user_edited_price', False)
            ),
            None,
        )
        if existing:
            existing['qty'] = float(FinancialEngine.quantize_qty(FinancialEngine.to_decimal(existing['qty']) + Decimal('1')))
            existing['price'] = float(final_price)
        else:
            self.cart.append({
                'id': product['id'],
                'name': product['name'],
                'price': float(final_price),
                'qty': 1.0,
                'tva': float(FinancialEngine.to_decimal(product.get('tva', 0))),
                'original_unit_price': float(final_price),
                'has_promo': bool(product.get('has_promo', False)),
                'original_price': float(FinancialEngine.to_decimal(product.get('original_price', final_price))),
                'price_semi': float(FinancialEngine.to_decimal(product.get('price_semi', 0))),
                'price_wholesale': float(FinancialEngine.to_decimal(product.get('price_wholesale', 0))),
                'special_prices': list(product.get('special_prices') or []),
                'is_user_edited_price': False,
                'is_special_price': False,
                'barcode': str(product.get('barcode', '')).strip(),
                'ref': str(product.get('ref') or product.get('product_ref') or ''),
                'stock': float(FinancialEngine.to_decimal(product.get('stock', 0))),
                'stock_store': float(FinancialEngine.to_decimal(product.get('stock_store', product.get('stock', 0)))),
                'stock_warehouse': float(FinancialEngine.to_decimal(product.get('stock_warehouse', 0))),
            })
        self._recalculate_and_apply_special_pricing(product['id'])
        self.update_cart_button()
        return True

    def _show_printer_error_dialog(self, title: str, message: str, icon: str = 'printer-off-outline', offer_select: bool = False):
        if threading.current_thread() is not threading.main_thread():
            Clock.schedule_once(lambda dt: self._show_printer_error_dialog(title, message, icon=icon, offer_select=offer_select), 0)
            return

        if getattr(self, 'printer_error_dialog', None):
            try:
                self.printer_error_dialog.dismiss()
            except Exception:
                pass

        accent = (0.85, 0.42, 0.0, 1) if offer_select else (0.82, 0.12, 0.12, 1)
        soft_bg = (1, 0.96, 0.90, 1) if offer_select else (1, 0.93, 0.93, 1)
        border_c = (0.94, 0.80, 0.62, 1) if offer_select else (0.94, 0.78, 0.78, 1)

        content = MDBoxLayout(
            orientation='vertical',
            size_hint_y=None,
            adaptive_height=True,
            spacing=dp(12),
            padding=[0, 0, 0, dp(2)],
        )
        badge = self._ui_icon_pill(icon, soft_bg, accent, size_dp=56, radius=28, icon_size='28sp')
        badge.pos_hint = {'center_x': 0.5}
        content.add_widget(badge)

        content.add_widget(
            MDLabel(
                text=title,
                halign='center',
                font_style='H6',
                bold=True,
                theme_text_color='Custom',
                text_color=accent,
                size_hint_y=None,
                height=dp(28),
            )
        )

        msg_card = MDCard(
            orientation='vertical',
            size_hint=(1, None),
            adaptive_height=True,
            radius=[12],
            elevation=0,
            md_bg_color=soft_bg,
            line_color=border_c,
            line_width=1,
            padding=[dp(14), dp(10)],
        )
        msg_card.add_widget(
            self._ui_wrap_label(
                message,
                font_style='Body2',
                halign='center',
                bold=True,
                theme_color='Custom',
                text_color=(0.22, 0.16, 0.16, 1),
                min_h=22,
            )
        )
        content.add_widget(msg_card)

        def _open_select(*args):
            if getattr(self, 'printer_error_dialog', None):
                self.printer_error_dialog.dismiss()
            self._selecting_printer_from_alert = True
            self.open_bluetooth_selector(None)

        if offer_select and platform == 'android':
            btns = MDBoxLayout(orientation='horizontal', spacing=dp(8), size_hint=(1, None), height=dp(48))
            btns.add_widget(
                self._ui_card_btn(
                    'FERMER',
                    (0.92, 0.93, 0.95, 1),
                    text_color=(0.35, 0.35, 0.4, 1),
                    size_hint_x=0.38,
                    font_size='12.5sp',
                    on_release=lambda x: self.printer_error_dialog.dismiss(),
                )
            )
            btns.add_widget(
                self._ui_card_btn(
                    'CHOISIR',
                    (0.09, 0.44, 0.84, 1),
                    icon='printer-wireless',
                    size_hint_x=0.62,
                    font_size='13sp',
                    elevation=1,
                    on_release=_open_select,
                )
            )
            content.add_widget(btns)
        else:
            content.add_widget(
                self._ui_card_btn(
                    'COMPRIS',
                    accent,
                    icon='check-circle-outline',
                    font_size='15sp',
                    elevation=1,
                    on_release=lambda x: self.printer_error_dialog.dismiss(),
                )
            )

        self.printer_error_dialog = MDDialog(
            title='',
            type='custom',
            content_cls=content,
            size_hint=(0.90, None),
            radius=[20, 20, 20, 20],
            buttons=[],
        )
        self.printer_error_dialog.open()

    def open_bluetooth_selector(self, instance):
        if platform != 'android' or BluetoothAdapter is None:
            self.notify('Fonction disponible uniquement sur Android', 'error')
            return
        try:
            adapter = BluetoothAdapter.getDefaultAdapter()
            if not adapter or not adapter.isEnabled():
                self.notify('Bluetooth désactivé !', 'error')
                return
            paired = adapter.getBondedDevices().toArray()
            current_mac = self.store.get('printer_config').get('mac', '').strip() if self.store.exists('printer_config') else ''

            content = MDBoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None, height=min(dp(420), Window.height * 0.68), padding=[0, dp(4), 0, 0])
            scroll = MDScrollView(size_hint_y=1, bar_width=dp(3))
            lst = MDBoxLayout(orientation='vertical', adaptive_height=True, spacing=dp(8), padding=[0, dp(2), dp(2), dp(4)])

            if not paired:
                empty_card = MDCard(orientation='vertical', size_hint=(1, None), height=dp(150), radius=[14], elevation=0, md_bg_color=(0.97, 0.98, 0.99, 1), line_color=(0.88, 0.90, 0.94, 1), line_width=1, padding=dp(16), spacing=dp(8))
                empty_card.add_widget(MDBoxLayout())
                empty_card.add_widget(MDIcon(icon='bluetooth-off', theme_text_color='Hint', font_size='38sp', halign='center', pos_hint={'center_x': 0.5}))
                empty_card.add_widget(MDLabel(text='Aucun appareil associé (Paired)', halign='center', font_style='Subtitle2', bold=True, theme_text_color='Secondary', adaptive_height=True))
                empty_card.add_widget(MDBoxLayout())
                lst.add_widget(empty_card)
            else:
                for dev in paired:
                    d_name, d_mac = str(dev.getName() or 'Imprimante Bluetooth'), str(dev.getAddress() or '')
                    is_sel = bool(current_mac and d_mac == current_mac)
                    card = MDCard(
                        orientation='horizontal',
                        size_hint=(1, None),
                        height=dp(62),
                        radius=[12],
                        elevation=0,
                        md_bg_color=(0.90, 0.95, 1, 1) if is_sel else (0.97, 0.98, 0.99, 1),
                        line_color=(0.09, 0.44, 0.84, 0.65) if is_sel else (0.88, 0.90, 0.94, 1),
                        line_width=1.3 if is_sel else 1,
                        padding=[dp(12), dp(8)],
                        spacing=dp(10),
                        ripple_behavior=True,
                        on_release=lambda x, n=d_name, m=d_mac: self.select_printer(n, m),
                    )
                    card.add_widget(
                        self._ui_icon_pill(
                            'printer-wireless',
                            (0.09, 0.44, 0.84, 0.14) if is_sel else (0.90, 0.92, 0.96, 1),
                            (0.09, 0.44, 0.84, 1) if is_sel else (0.35, 0.40, 0.48, 1),
                            size_dp=40,
                            icon_size='21sp',
                        )
                    )
                    info = MDBoxLayout(orientation='vertical', size_hint_x=1, adaptive_height=True, spacing=dp(2), pos_hint={'center_y': 0.5})
                    info.add_widget(MDLabel(text=d_name, font_style='Subtitle2', bold=True, theme_text_color='Primary', shorten=True, adaptive_height=True))
                    info.add_widget(MDLabel(text=d_mac, font_style='Caption', theme_text_color='Secondary', shorten=True, adaptive_height=True))
                    card.add_widget(info)
                    card.add_widget(
                        MDIcon(
                            icon='check-circle' if is_sel else 'chevron-right',
                            theme_text_color='Custom' if is_sel else 'Hint',
                            text_color=(0.09, 0.44, 0.84, 1) if is_sel else (0.5, 0.5, 0.5, 1),
                            font_size='21sp',
                            size_hint_x=None,
                            width=dp(22),
                            pos_hint={'center_y': 0.5},
                        )
                    )
                    lst.add_widget(card)

            scroll.add_widget(lst)
            content.add_widget(scroll)
            content.add_widget(self._ui_card_btn('ANNULER', (0.92, 0.93, 0.95, 1), text_color=(0.35, 0.35, 0.4, 1), height=46, on_release=lambda x: self.bt_dialog.dismiss()))

            self.bt_dialog = MDDialog(title='Choisir une imprimante', type='custom', content_cls=content, size_hint=(0.92, None), radius=[18, 18, 18, 18], buttons=[])
            self._fit_dialog(self.bt_dialog)
            self.bt_dialog.open()
        except Exception as exc:
            self.notify(f'Erreur Bluetooth : {exc}', 'error')

    def select_printer(self, name: str, mac: str):
        conf = self.store.get('printer_config') if self.store.exists('printer_config') else {}
        self.store.put('printer_config', name=name, mac=mac, auto=conf.get('auto', True), auto_server=conf.get('auto_server', False))
        if getattr(self, 'bt_dialog', None):
            self.bt_dialog.dismiss()
        if getattr(self, '_selecting_printer_from_alert', False):
            self._selecting_printer_from_alert = False
        else:
            self.open_ip_settings()
        self.notify(f'Imprimante enregistrée : {name}', 'success')

    def clear_printer_selection(self, instance):
        self.store.put('printer_config', name='', mac='', auto=False, auto_server=False)
        self.open_ip_settings()
        self.notify('Imprimante supprimée', 'info')

    def print_ticket_bluetooth(self, transaction_data: dict, show_error_dialog: bool = False):
        if platform != 'android' or BluetoothAdapter is None:
            self._print_cooldown_until = 0.0
            if show_error_dialog:
                self._show_printer_error_dialog(
                    'Impression non disponible',
                    "L'impression Bluetooth 80 mm est disponible uniquement sur appareil Android.",
                    icon='printer-off-outline',
                )
            return
        tx_data = transaction_data or {}
        if tx_data.get('is_expense'):
            self._print_cooldown_until = 0.0
            return
        dt_code = str(tx_data.get('doc_type', '')).strip().upper()
        if dt_code in (DOC_FC, DOC_FP, DOC_FF, DOC_DP, DOC_BI, DOC_BE, DOC_BS, DOC_DS):
            self._print_cooldown_until = 0.0
            return
        if not self.store.exists('printer_config'):
            self._print_cooldown_until = 0.0
            if show_error_dialog:
                self._show_printer_error_dialog(
                    'Aucune imprimante liée',
                    "Aucune imprimante Bluetooth n'est configurée.\n\nVeuillez choisir votre imprimante dans la liste.",
                    icon='printer-alert',
                    offer_select=True,
                )
            else:
                self.notify('Imprimante non configurée', 'error')
            return
        conf = self.store.get('printer_config')
        target_mac = str(conf.get('mac', '') or '').strip()
        if not target_mac:
            self._print_cooldown_until = 0.0
            if show_error_dialog:
                self._show_printer_error_dialog(
                    'Aucune imprimante liée',
                    "Aucune imprimante Bluetooth n'est configurée.\n\nVeuillez choisir votre imprimante dans la liste.",
                    icon='printer-alert',
                    offer_select=True,
                )
            else:
                self.notify('Imprimante non configurée', 'error')
            return

        lock = getattr(self, '_print_lock', None)
        if lock is None:
            lock = threading.Lock()
            self._print_lock = lock

        p_name = str(conf.get('name', '') or '').strip() or target_mac

        with lock:
            self._is_printing_bt = True
            sock = None
            out = None
            had_error = False
            connected = False
            err_title = "Erreur d'impression"
            err_msg = "Impossible d'imprimer le ticket."
            err_icon = 'printer-off-outline'
            offer_sel = False
            try:
                adapter = BluetoothAdapter.getDefaultAdapter()
                if not adapter or not adapter.isEnabled():
                    had_error = True
                    err_title = 'Bluetooth désactivé'
                    err_msg = "Le Bluetooth du téléphone est éteint.\n\nVeuillez activer le Bluetooth puis réessayer."
                    err_icon = 'bluetooth-off'
                    self.notify('Bluetooth désactivé', 'error')
                    return
                device = adapter.getRemoteDevice(target_mac)
                uuid = UUID.fromString('00001101-0000-1000-8000-00805F9B34FB')
                img = self.create_receipt_image(tx_data)
                raster_chunks = self.get_image_raster_data(img)
                num_chunks = len(raster_chunks)
                drain_wait = max(0.6, min(6.0, 0.5 + num_chunks * 0.18))
                cut_wait = max(0.8, min(3.5, 0.6 + num_chunks * 0.08))
                est_remaining = num_chunks * 0.15 + drain_wait + cut_wait + 1.2
                self._print_cooldown_until = max(getattr(self, '_print_cooldown_until', 0.0), time.monotonic() + est_remaining)

                sock = device.createRfcommSocketToServiceRecord(uuid)
                sock.connect()
                connected = True
                time.sleep(0.35)
                out = sock.getOutputStream()
                out.write(b'\x1b@')
                out.flush()
                time.sleep(0.2)
                for chunk in raster_chunks:
                    out.write(chunk)
                    out.flush()
                    time.sleep(0.15)
                time.sleep(drain_wait)
                out.write(b'\n\n\n')
                out.flush()
                time.sleep(0.25)
                out.write(b'\x1dV\x00')
                out.flush()
                time.sleep(cut_wait)
            except Exception as exc:
                had_error = True
                exc_l = str(exc).lower()
                if 'permission' in exc_l or 'security' in exc_l:
                    err_title = 'Permission Bluetooth requise'
                    err_msg = "L'application n'a pas l'autorisation d'accéder au Bluetooth.\n\nVeuillez autoriser « Appareils à proximité » dans les paramètres Android."
                    err_icon = 'shield-alert-outline'
                elif not connected:
                    err_title = 'Imprimante éteinte ou hors portée'
                    err_msg = (
                        f"Impossible de se connecter à l'imprimante ({p_name}).\n\n"
                        "• Vérifiez que l'imprimante est allumée (ON).\n"
                        "• Vérifiez qu'elle est à proximité du téléphone."
                    )
                    err_icon = 'printer-off-outline'
                else:
                    err_title = "Erreur d'impression"
                    err_msg = (
                        "La connexion a été interrompue pendant l'impression.\n\n"
                        "• Vérifiez que l'imprimante est allumée et chargée de papier.\n"
                        "• Vérifiez la batterie et la connexion Bluetooth."
                    )
                    err_icon = 'alert-circle-outline'
                self.notify("Erreur d'impression Bluetooth", 'error')
            finally:
                if out is not None:
                    try:
                        out.close()
                    except Exception:
                        pass
                if sock is not None:
                    try:
                        sock.close()
                    except Exception:
                        pass
                if had_error:
                    self._print_cooldown_until = 0.0
                    self._is_printing_bt = False
                    if show_error_dialog:
                        self._show_printer_error_dialog(err_title, err_msg, icon=err_icon, offer_select=offer_sel)
                    time.sleep(0.4)
                else:
                    time.sleep(0.6)
                    self._is_printing_bt = False

    @staticmethod
    def get_wrapped_text(text: str, font, max_width: int) -> list:
        lines = []
        if not text:
            return lines
        current_line = []
        for word in text.split(' '):
            current_line.append(word)
            bbox = font.getbbox(' '.join(current_line))
            if (bbox[2] - bbox[0]) > max_width:
                if len(current_line) == 1:
                    lines.append(current_line[0])
                    current_line = []
                else:
                    current_line.pop()
                    lines.append(' '.join(current_line))
                    current_line = [word]
        if current_line:
            lines.append(' '.join(current_line))
        return lines

    def create_receipt_image(self, transaction_data: dict) -> Image.Image:
        paper_width = 576
        margin = 10
        items = transaction_data.get('items', [])
        canvas_h = max(4500, 1200 + len(items) * 180)
        image = Image.new('RGB', (paper_width, canvas_h), (255, 255, 255))
        draw = ImageDraw.Draw(image)
        try:
            font_reg = ImageFont.truetype(FONT_FILE, 24)
            font_bold = ImageFont.truetype(FONT_FILE, 24)
            font_large = ImageFont.truetype(FONT_FILE, 40)
            font_med = ImageFont.truetype(FONT_FILE, 28)
        except Exception:
            font_reg = font_bold = font_large = font_med = ImageFont.load_default()

        def _draw_line(text, y_pos, font_obj, align='left'):
            if not text:
                return y_pos
            vis = ar_visual(str(text))
            bbox = font_obj.getbbox(vis)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            x_pos = margin if align == 'left' else ((paper_width - tw) // 2 if align == 'center' else paper_width - tw - margin)
            draw.text((x_pos, y_pos), vis, font=font_obj, fill=(0, 0, 0))
            return y_pos + th + 8

        def _sep(curr_y):
            draw.line([(margin, curr_y), (paper_width - margin, curr_y)], fill=(0, 0, 0), width=2)
            return curr_y + 10

        def _lr(left, right, font_obj, y_pos, is_bold=False):
            l, r = ar_visual(str(left)), ar_visual(str(right))
            br, bl = font_obj.getbbox(r), font_obj.getbbox(l)
            xr = paper_width - (br[2] - br[0]) - margin
            draw.text((margin, y_pos), l, font=font_obj, fill=(0, 0, 0))
            draw.text((xr, y_pos), r, font=font_obj, fill=(0, 0, 0))
            if is_bold:
                draw.text((margin + 1, y_pos), l, font=font_obj, fill=(0, 0, 0))
                draw.text((xr + 1, y_pos), r, font=font_obj, fill=(0, 0, 0))
            return max(br[3] - br[1], bl[3] - bl[1], 30) + 8

        doc_type = str(transaction_data.get('doc_type', '')).strip()
        amt_dec = FinancialEngine.to_decimal(transaction_data.get('amount', 0))
        is_simple = transaction_data.get('is_simple_payment', False) or (not items and amt_dec != 0)
        is_supplier = doc_type in (DOC_BA, DOC_FF, DOC_RF, DOC_DP, DOC_BI, DOC_BE)
        if is_simple:
            pay_type = transaction_data.get('type', '')
            desc_l = str(transaction_data.get('desc', '')).lower()
            if pay_type == 'supplier_pay' or any(k in desc_l for k in ('règlement', 'reglement', 'supplier')):
                is_supplier = True

        if is_simple:
            c_label = str(transaction_data.get('custom_label', '')).upper()
            desc_upper = str(transaction_data.get('desc', '')).upper()
            combined_lbl = f'{c_label} {desc_upper}'
            if any(k in combined_lbl for k in ('REGLEMENT', 'RÈGLEMENT', 'VERSEMENT')):
                doc_title = 'REGLEMENT' if is_supplier else 'VERSEMENT'
            elif 'CREDIT' in combined_lbl or 'CRÉDIT' in combined_lbl:
                doc_title = 'CREDIT'
            elif transaction_data.get('is_simple_payment'):
                doc_title = ('REGLEMENT' if is_supplier else 'VERSEMENT') if amt_dec >= 0 else 'CREDIT'
            else:
                doc_title = ('REGLEMENT' if is_supplier else 'VERSEMENT') if amt_dec < 0 else 'CREDIT'
        else:
            doc_title = RECEIPT_TITLES_FR.get(doc_type, doc_type or 'TICKET')

        y = 10
        header_conf = self.store.get('print_header') if self.store.exists('print_header') else {}
        y = _draw_line(header_conf.get('name', 'MagPro Store'), y, font_large, 'center')
        if header_conf.get('address'):
            y = _draw_line(header_conf['address'], y, font_reg, 'center')
        if header_conf.get('phone'):
            y = _draw_line(f"Tél : {header_conf['phone']}", y, font_reg, 'center')
        y = _sep(y + 5)
        y = _draw_line(doc_title, y, font_large, 'center')
        y = _sep(y + 5)

        ref_text = str(transaction_data.get('invoice_number') or transaction_data.get('description') or transaction_data.get('desc') or transaction_data.get('server_id') or '')
        if not is_simple and ref_text and ref_text != 'None':
            y = _draw_line(f'Bon N° : {ref_text}', y, font_med, 'left')

        ts_str = str(transaction_data.get('timestamp') or transaction_data.get('time') or datetime.now().strftime('%Y-%m-%d %H:%M'))[:16]
        user_str = transaction_data.get('user_name', self.current_user_name)

        ent_raw = transaction_data.get('entity_name') or transaction_data.get('entity')
        if not ent_raw and transaction_data.get('entity_id'):
            eid = str(transaction_data['entity_id'])
            found = next((c for c in self.all_clients if str(c['id']) == eid), None) or next((s for s in self.all_suppliers if str(s['id']) == eid), None)
            if found:
                ent_raw = found.get('name')
        if not ent_raw:
            if doc_type == DOC_TR:
                loc = transaction_data.get('purchase_location') or transaction_data.get('location', LOC_STORE)
                ent_raw = 'Magasin -> Dépôt' if loc == LOC_STORE else 'Dépôt -> Magasin'
            else:
                ent_raw = 'Passager'

        y = _draw_line(f'Date : {ts_str}', y, font_reg, 'left')
        y = _draw_line(f'Par : {user_str}', y, font_reg, 'left')
        if doc_type == DOC_TR:
            clean_tr = str(ent_raw).replace('Mag', 'Magasin').replace('Dép', 'Dépôt').replace('Dep', 'Dépôt').replace('➔', ' -> ')
            y = _draw_line(clean_tr, y, font_med, 'left')
        else:
            y = _draw_line(f"{'Fournisseur' if is_supplier else 'Client'} : {ent_raw}", y, font_med, 'left')
        y = _sep(y + 5)

        if is_simple:
            y += 20
            y = _draw_line('MONTANT', y, font_large, 'center')
            y = _draw_line(FinancialEngine.format_money_plain(abs(amt_dec)), y, font_large, 'center')
            y += 25
            draw.line([(margin + 100, y), (paper_width - margin - 100, y)], fill=(0, 0, 0), width=1)
            y += 15
            y = _draw_line('Merci de votre fidélité !', y, font_med, 'center')
            return image.crop((0, 0, paper_width, y + 25))

        is_invoice = doc_type in (DOC_FC, DOC_FF, DOC_FP)
        calc_ht = Decimal('0.00')
        calc_tva = Decimal('0.00')
        for item in items:
            raw_prod = item.get('name', 'Article')
            qty = FinancialEngine.to_decimal(item.get('qty', 0))
            price = FinancialEngine.to_decimal(item.get('price', 0))
            tva_rate = FinancialEngine.to_decimal(item.get('tva', 0)) if is_invoice else Decimal('0')

            for line in self.get_wrapped_text(raw_prod, font_bold, paper_width - 2 * margin):
                y = _draw_line(line, y, font_bold, 'right')

            q_str = FinancialEngine.format_qty(qty)
            if doc_type in (DOC_TR, DOC_BE, DOC_BS):
                y = _draw_line(f'Qté : {q_str}', y, font_large, 'center')
                draw.line([(margin + 50, y - 2), (paper_width - margin - 50, y - 2)], fill=(200, 200, 200), width=1)
                y += 10
                continue

            line_ht = FinancialEngine.quantize_money(qty * price)
            line_tva = FinancialEngine.quantize_money(line_ht * (tva_rate / Decimal('100')))
            line_ttc = line_ht + line_tva
            calc_ht += line_ht
            calc_tva += line_tva

            calc_str = f'{q_str} x {FinancialEngine.format_money_plain(price)}' + (f' (TVA {int(tva_rate)}%)' if tva_rate > 0 else '')
            y += _lr(calc_str, f'= {FinancialEngine.format_money_plain(line_ttc)}', font_reg, y)
            draw.line([(margin + 50, y - 2), (paper_width - margin - 50, y - 2)], fill=(200, 200, 200), width=1)
            y += 5

        y = _sep(y + 10)
        if doc_type not in (DOC_TR, DOC_BE, DOC_BS):
            p_info = transaction_data.get('payment_info', {})
            saved_paid = FinancialEngine.to_decimal(p_info.get('amount', transaction_data.get('paid_amount', 0)))
            pay_method = transaction_data.get('payment_method') or p_info.get('method', '')
            saved_timbre = FinancialEngine.to_decimal(p_info.get('timbre', 0))

            final_timbre = Decimal('0.00')
            if doc_type in (DOC_FC, DOC_FF) and ServerProtocol.is_cash_payment(pay_method):
                final_timbre = saved_timbre if saved_timbre > 0 else FinancialEngine.calculate_stamp_duty(calc_ht + calc_tva)

            total_net = FinancialEngine.quantize_money(calc_ht + calc_tva + final_timbre)
            if calc_tva > 0:
                y += _lr('Total HT :', FinancialEngine.format_money_plain(calc_ht), font_med, y)
                y += _lr('Total TVA :', FinancialEngine.format_money_plain(calc_tva), font_med, y)
            if final_timbre > 0:
                y += _lr('Droit Timbre :', FinancialEngine.format_money_plain(final_timbre), font_med, y)
            if calc_tva > 0 or final_timbre > 0:
                draw.line([(margin, y + 5), (paper_width - margin, y + 5)], fill=(0, 0, 0), width=1)
                y += 10
            y += _lr('TOTAL :', FinancialEngine.format_money_plain(total_net), font_large, y + 10, True) + 10

            if not ServerProtocol.is_default_entity_name(str(ent_raw)):
                reste = FinancialEngine.quantize_money(total_net - saved_paid)
                if reste > Decimal('0.05'):
                    y += _lr('VERSEMENT :', FinancialEngine.format_money_plain(saved_paid), font_med, y)
                    y += _lr('RESTE :', FinancialEngine.format_money_plain(abs(reste)), font_med, y, True)

        y += 25
        draw.line([(margin + 100, y), (paper_width - margin - 100, y)], fill=(0, 0, 0), width=1)
        y += 15
        y = _draw_line('Merci de votre fidélité !', y, font_med, 'center')
        return image.crop((0, 0, paper_width, y + 25))

    @staticmethod
    def get_image_raster_data(image: Image.Image) -> list:
        max_width = 576
        if image.width > max_width:
            ratio = max_width / float(image.width)
            image = image.resize((max_width, int(image.height * ratio)), Image.Resampling.LANCZOS)
        if image.width % 8 != 0:
            image = image.crop((0, 0, (image.width // 8) * 8, image.height))
        image = image.convert('1')
        width, height = image.size
        bytes_per_row = width // 8
        band_height = 120
        chunks = []
        for y in range(0, height, band_height):
            cur_h = min(band_height, height - y)
            band = image.crop((0, y, width, y + cur_h))
            cmd = b'\x1dv0\x00' + bytes([bytes_per_row % 256, bytes_per_row // 256, cur_h % 256, cur_h // 256])
            chunks.append(cmd + bytearray(b ^ 255 for b in band.tobytes()))
        return chunks

    def start_gps_service(self, ask_permission: bool = True):
        if platform != 'android' or NativeLocationListener is None:
            return
        gps_enabled = self.store.get('gps_config').get('enabled', True) if self.store.exists('gps_config') else True
        if not gps_enabled:
            return
        if not hasattr(self, 'kalman_filter'):
            self.kalman_filter = KalmanLatLon(q_metres_per_second=3.0)

        def _attach_gps_on_ui_thread():
            from android.runnable import run_on_ui_thread

            @run_on_ui_thread
            def _do_start():
                try:
                    activity = PythonActivity.mActivity
                    if activity is None:
                        return
                    self.location_manager = activity.getSystemService(Context.LOCATION_SERVICE)
                    if self.location_manager is None:
                        return
                    if not hasattr(self, 'location_listener') or self.location_listener is None:
                        self.location_listener = NativeLocationListener(self.on_native_location)

                    try:
                        self.location_manager.removeUpdates(self.location_listener)
                    except Exception:
                        pass

                    Looper = autoclass('android.os.Looper')
                    main_looper = Looper.getMainLooper()
                    started_any = False

                    for prov in (LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER, LocationManager.PASSIVE_PROVIDER):
                        try:
                            min_t = 3000 if prov == LocationManager.GPS_PROVIDER else 5000
                            min_d = 3.0 if prov == LocationManager.GPS_PROVIDER else 5.0
                            self.location_manager.requestLocationUpdates(prov, min_t, min_d, self.location_listener, main_looper)
                            started_any = True
                        except Exception:
                            pass

                    if started_any:
                        for prov in (LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER):
                            try:
                                last_loc = self.location_manager.getLastKnownLocation(prov)
                                if last_loc is not None:
                                    self.on_native_location(last_loc)
                            except Exception:
                                pass

                    try:
                        pm = activity.getSystemService(Context.POWER_SERVICE)
                        if pm is not None:
                            if not getattr(self, 'wake_lock', None):
                                self.wake_lock = pm.newWakeLock(1, 'MagPro:GPSLock')
                                self.wake_lock.setReferenceCounted(False)
                            if not self.wake_lock.isHeld():
                                self.wake_lock.acquire()
                    except Exception:
                        pass
                except Exception:
                    self.notify("Erreur d'initialisation GPS", 'error')

            _do_start()

        try:
            from android.permissions import check_permission
            has_fine = check_permission(Permission.ACCESS_FINE_LOCATION)
            has_coarse = check_permission(Permission.ACCESS_COARSE_LOCATION)
        except Exception:
            has_fine = False
            has_coarse = False

        if has_fine or has_coarse:
            _attach_gps_on_ui_thread()
            return

        if not ask_permission:
            return

        def _on_perm(permissions, grants):
            if not grants or not any(grants):
                self.notify('Permission GPS refusée', 'error')
                return
            _attach_gps_on_ui_thread()

        request_permissions([Permission.ACCESS_FINE_LOCATION, Permission.ACCESS_COARSE_LOCATION], _on_perm)

    def stop_gps_service(self):
        if platform != 'android':
            return
        try:
            from android.runnable import run_on_ui_thread

            @run_on_ui_thread
            def _do_stop():
                try:
                    if getattr(self, 'location_manager', None) and getattr(self, 'location_listener', None):
                        self.location_manager.removeUpdates(self.location_listener)
                    if getattr(self, 'wake_lock', None):
                        try:
                            if self.wake_lock.isHeld():
                                self.wake_lock.release()
                        except Exception:
                            pass
                        self.wake_lock = None
                except Exception:
                    pass

            _do_stop()
        except Exception:
            pass

    def on_native_location(self, location):
        if location is None:
            return
        try:
            if not self.is_better_location(location, getattr(self, 'current_best_location', None)):
                return
            accuracy = float(location.getAccuracy())
            if accuracy > 50:
                return
            self.current_best_location = location
            raw_lat, raw_lon = float(location.getLatitude()), float(location.getLongitude())
            speed = float(location.getSpeed()) * 3.6
            ts_ms = float(location.getTime())
            safe_acc = max(1.0, accuracy)
            if hasattr(self, 'kalman_filter'):
                lat, lon = self.kalman_filter.process(raw_lat, raw_lon, safe_acc, ts_ms)
            else:
                lat, lon = raw_lat, raw_lon
            ts_sec = time.time()
            key = f'{int(ts_sec)}_{random.randint(100, 999)}'
            if getattr(self, '_gps_store_lock', None) is None:
                self._gps_store_lock = threading.Lock()
            with self._gps_store_lock:
                self.gps_store.put(key, lat=lat, lon=lon, speed=speed, accuracy=accuracy, timestamp=ts_sec, date=str(datetime.now().date()), synced=False)
            self.sync_gps_data()
        except Exception:
            pass

    @staticmethod
    def is_better_location(location, current_best) -> bool:
        if current_best is None:
            return True
        time_delta = location.getTime() - current_best.getTime()
        if time_delta > 120000:
            return True
        if time_delta < -120000:
            return False
        acc_delta = int(location.getAccuracy() - current_best.getAccuracy())
        if acc_delta < 0:
            return True
        if time_delta > 0 and acc_delta <= 0:
            return True
        same_prov = bool(location.getProvider() and current_best.getProvider() and location.getProvider() == current_best.getProvider())
        return time_delta > 0 and acc_delta <= 200 and same_prov

    def sync_gps_data(self):
        if not self.is_server_reachable or self.sync_paused or self.is_gps_syncing:
            return
        if not self.current_user_name:
            if self.store.exists('credentials'):
                self.current_user_name = self.store.get('credentials').get('username', '')
            if not self.current_user_name:
                return

        if getattr(self, '_gps_store_lock', None) is None:
            self._gps_store_lock = threading.Lock()

        with self._gps_store_lock:
            unsynced = [k for k in self.gps_store.keys() if not self.gps_store.get(k).get('synced', False)]
            if not unsynced:
                return
            unsynced.sort(key=lambda k: self.gps_store.get(k).get('timestamp', 0))
            batch_keys = unsynced[:50]
            payload = [
                {
                    'username': self.current_user_name,
                    'lat': self.gps_store.get(k)['lat'],
                    'lon': self.gps_store.get(k)['lon'],
                    'speed': self.gps_store.get(k).get('speed', 0),
                    'timestamp': self.gps_store.get(k)['timestamp'],
                    'key': k,
                }
                for k in batch_keys
            ]
            has_more = len(unsynced) > 50

        self.is_gps_syncing = True
        url = f'{self.api_base}/api/update_location'
        headers = ApiClient.build_headers()

        def _worker():
            ok = False
            try:
                res = requests.post(url, json=payload, headers=headers, timeout=8, verify=False)
                if res.status_code in (200, 201):
                    ok = True
                    with self._gps_store_lock:
                        for it in payload:
                            k = it['key']
                            if self.gps_store.exists(k):
                                stored = self.gps_store.get(k)
                                stored['synced'] = True
                                self.gps_store.put(k, **stored)
            except Exception:
                pass
            finally:
                self.is_gps_syncing = False
                if ok and has_more:
                    self.sync_gps_data()

        threading.Thread(target=_worker, daemon=True).start()

    def cleanup_old_gps_logs(self):
        try:
            today_str = str(datetime.now().date())
            for k in [key for key in self.gps_store.keys() if self.gps_store.get(key).get('date') != today_str]:
                self.gps_store.delete(k)
        except Exception:
            pass

    def go_back(self):
        try:
            Window.release_all_keyboards()
            self._edit_return_context = None
            self.editing_transaction_key = None
            self.current_editing_server_id = None
            self.editing_payment_amount = None
            self.editing_payment_method = ''
            self.original_doc_type = None
            self.forced_miroir_data = None
            if getattr(self, 'search_field', None):
                self.search_field.set_raw_value('')
            self.cart = []
            self.update_cart_button()
            self.current_mode = 'sale'
            if self.is_server_reachable:
                self.fetch_products(target_mode='sale')
            else:
                self.load_products_from_cache()
            self.sm.current = 'dashboard'
            self._reset_notification_state(0)
        except Exception:
            self.sm.current = 'dashboard'

    def force_reset_app_state(self):
        self.is_transaction_in_progress = False
        try:
            self.close_barcode_scanner()
        except Exception:
            pass
        for d_name in ('loading_sync_dialog', 'sync_articles_dialog'):
            obj = getattr(self, d_name, None)
            if obj:
                try:
                    obj.dismiss()
                except Exception:
                    pass
                setattr(self, d_name, None)

    def on_keyboard(self, window, key, scancode, codepoint, modifier):
        if key == 27:
            self.handle_back_button()
            return True
        return False

    def handle_back_button(self):
        if getattr(self, 'scan_dialog', None):
            self.close_barcode_scanner()
            return
        act_dlg = getattr(self, 'activation_dialog_ref', None)
        if act_dlg and act_dlg.parent:
            if getattr(self, '_activation_trial_expired', True):
                return
            self.continue_trial(act_dlg)
            return

        win_children = list(Window.children)
        if win_children and isinstance(win_children[0], MDDatePicker):
            win_children[0].dismiss()
            return

        dialogs = (
            'printer_error_dialog',
            'note_dialog', 'smart_pdf_dialog', 'server_alert_dialog', 'stock_error_dialog',
            'exp_cat_dialog', '_active_filter_dialog', 'hist_filter_dialog',
            'del_exp_dialog', 'confirm_del_dialog', 'del_confirm_dialog', 'del_conf_dialog',
            'overpay_dialog', 'debt_dialog', 'pay_dialog', 'edit_dialog', 'simple_pay_dialog',
            'zoom_dialog', 'bt_dialog', 'family_dialog', 'filter_dialog', 'options_dialog',
            'cat_dialog', 'ae_dialog', 'entity_dialog', 'entity_hist_dialog', 'srv_dialog',
            'pending_dialog', 'history_exp_dialog', 'expense_dialog', 'mgmt_dialog',
            'dialog_select_magasin', 'dialog_edit_srv', 'stores_dialog', 'multi_status_dialog',
            'sync_report_dialog', 'loading_sync_dialog', 'sync_articles_dialog',
            'remote_transfer_dialog', 'remote_stock_dialog', 'split_hist_dialog',
            'sync_modal', 'prep_dialog', 'stock_loading_dialog',
            'login_error_dialog', 'logout_diag', 'exit_dialog', 'dialog',
        )
        open_dialogs = []
        seen_ids = set()
        for idx, d_name in enumerate(dialogs):
            d = getattr(self, d_name, None)
            if d and d.parent and id(d) not in seen_ids:
                seen_ids.add(id(d))
                z_idx = win_children.index(d) if d in win_children else (10000 + idx)
                open_dialogs.append((z_idx, d_name, d))
        if open_dialogs:
            open_dialogs.sort(key=lambda item: item[0])
            _, top_name, top_dlg = open_dialogs[0]
            try:
                top_dlg.dismiss()
            except Exception:
                pass
            setattr(self, top_name, None)
            if top_name == 'stock_error_dialog':
                self.is_showing_alert = False
            return

        cur_screen = self.sm.current
        if cur_screen == 'cart':
            self.back_to_products()
        elif cur_screen == 'products':
            self.go_back()
        elif cur_screen in ('dashboard', 'login'):
            self.show_exit_confirmation()

    def show_exit_confirmation(self):
        def _hard_exit():
            self.force_reset_app_state()
            self.stop()
            sys.exit(0)

        self.exit_dialog = self._ui_confirm_dialog(
            title='Fermeture',
            message="Voulez-vous vraiment quitter l'application ?",
            confirm_text='OUI, QUITTER',
            cancel_text='NON',
            icon='power',
            confirm_icon='power',
            accent_color=(0.82, 0.12, 0.12, 1),
            soft_bg=(0.96, 0.97, 0.99, 1),
            border_color=(0.88, 0.90, 0.94, 1),
            on_confirm=_hard_exit,
        )


# ================= 8. RAPPORT D'ERREURS GLOBAL & POINT D'ENTRÉE =========================

def send_error_to_telegram(error_traceback: str, error_type: str = 'Erreur Système'):
    def _worker():
        bot_token = 'GITHUB_SECRET_TELEGRAM_BOT_TOKEN'
        master_admin_id = 'GITHUB_SECRET_TELEGRAM_ADMIN_ID'
        if 'GITHUB_SECRET' in bot_token or 'GITHUB_SECRET' in master_admin_id:
            return
        device_id = 'PC_WINDOWS'
        if platform == 'android' and PythonActivity is not None:
            try:
                resolver = PythonActivity.mActivity.getContentResolver()
                secure = autoclass('android.provider.Settings$Secure')
                device_id = str(secure.getString(resolver, secure.ANDROID_ID))
            except Exception:
                device_id = 'ANDROID_ERROR'

        err_type_map = {
            'Console Exception Hook': 'Exception Non Gérée (Console)',
            'App Critical Crash': "Arrêt Critique de l'Application",
            'Crash Application': "Arrêt Critique de l'Application",
        }
        error_type_fr = err_type_map.get(str(error_type), str(error_type))
        time_now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        safe_tb = str(error_traceback or '').replace('```', "'''")
        if len(safe_tb) > 3500:
            safe_tb = '... [TRONQUÉ] ...\n' + safe_tb[-3500:]
        msg = (
            f"🚨 *RAPPORT D'ERREUR - {APP_NAME}* 🚨\n\n"
            f"🏷 *Version :* `v{APP_VERSION}`\n"
            f"📱 *Appareil :* `{device_id}`\n"
            f"⏰ *Heure :* `{time_now}`\n"
            f"📌 *Type :* {error_type_fr}\n\n"
            f"🛠 *Détails :*\n```python\n{safe_tb}\n```"
        )
        try:
            requests.post(
                f'https://api.telegram.org/bot{bot_token}/sendMessage',
                json={'chat_id': master_admin_id, 'text': msg, 'parse_mode': 'Markdown'},
                timeout=10,
            )
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def console_excepthook(exc_type, exc_value, exc_tb):
    import traceback
    traceback.print_exception(exc_type, exc_value, exc_tb)
    err_msg = ''.join(traceback.format_exception(exc_type, exc_value, exc_tb))
    send_error_to_telegram(err_msg, error_type='Console Exception Hook')


sys.excepthook = console_excepthook

if __name__ == '__main__':
    try:
        StockApp().run()
    except Exception:
        import traceback
        err_msg = traceback.format_exc()
        send_error_to_telegram(err_msg, error_type='App Critical Crash')
        try:
            with open('crash_log.txt', 'w', encoding='utf-8') as f:
                f.write(err_msg)
        except Exception:
            pass
