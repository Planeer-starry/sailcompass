import os
import re

from .schema import https_url


OFF = 'https://world.openfoodfacts.org/api/v2/search'
BRAVE = 'https://api.search.brave.com/res/v1/web/search'
EBAY = 'https://api.ebay.com/buy/browse/v1/item_summary/search'
COUNTRIES = {
    '美国': ('US', 'united-states', 'ebay.com'), '英国': ('GB', 'united-kingdom', 'ebay.co.uk'),
    '德国': ('DE', 'germany', 'ebay.de'), '法国': ('FR', 'france', 'ebay.fr'), '日本': ('JP', 'japan', None),
    '加拿大': ('CA', 'canada', 'ebay.ca'), '澳大利亚': ('AU', 'australia', 'ebay.com.au'),
    '意大利': ('IT', 'italy', 'ebay.it'), '西班牙': ('ES', 'spain', 'ebay.es'),
}
TAXONOMY = {
    '花生酱': 'peanut-butters', 'peanut butter': 'peanut-butters', 'peanut butters': 'peanut-butters',
    '咖啡': 'coffees', 'coffee': 'coffees', '巧克力': 'chocolates', 'chocolate': 'chocolates',
    '茶': 'teas', 'tea': 'teas', '谷物早餐': 'breakfast-cereals', 'cereal': 'breakfast-cereals',
    '饼干': 'biscuits', 'biscuit': 'biscuits', '曲奇': 'cookies', 'cookie': 'cookies',
    '果汁': 'fruit-juices', 'juice': 'fruit-juices', '蜂蜜': 'honeys', 'honey': 'honeys',
    '燕麦片': 'oat-flakes', 'oats': 'oat-flakes', '辣椒酱': 'hot-sauces', 'hot sauce': 'hot-sauces',
}
PLATFORM_DOMAINS = {'Amazon': 'amazon.com', 'Etsy': 'etsy.com', 'TikTok Shop': 'shop.tiktok.com',
                    'Walmart': 'walmart.com', 'AliExpress': 'aliexpress.com'}


def env(name):
    return os.getenv('MARKET_RESEARCH_' + name, '').strip()


def country_for(scope):
    return COUNTRIES.get(scope.market, (None, None, None))


def food_tag(scope):
    key = (scope.query or scope.category).strip().casefold()
    if key in TAXONOMY:
        return TAXONOMY[key]
    if re.fullmatch(r'en:[a-z0-9]+(?:-[a-z0-9]+)*', key):
        return key[3:]
    return None


def approved_pages():
    return list(dict.fromkeys(url for entry in env('PUBLIC_URLS').split(';') if (url := https_url(entry.strip()))))[:4]


def state(scope):
    country, _, ebay_domain = country_for(scope)
    brave_ready = bool(env('BRAVE_API_KEY') and env('BRAVE_STORAGE_RIGHTS') == '1')
    ebay_ready = bool(env('EBAY_CLIENT_ID') and env('EBAY_CLIENT_SECRET') and env('EBAY_RESEARCH_RIGHTS') == '1')
    return {
        'open_food_facts': ('Open Food Facts', 'disabled' if env('OPEN_FOOD_FACTS') == '0' else
                            'ready' if country and food_tag(scope) else 'out_of_scope',
                            '包装食品开放目录。可试搜「花生酱、咖啡、巧克力」或输入 en: 分类标签。'),
        'brave': ('Brave Search', 'ready' if brave_ready else 'unconfigured', '需在服务端配置搜索密钥和结果存储授权。'),
        'ebay': ('eBay Browse', 'out_of_scope' if scope.platform.casefold() != 'ebay' or not ebay_domain else
                 'ready' if ebay_ready else 'unconfigured', '需要 eBay 生产权限和覆盖本功能的研究数据使用授权。'),
        'public_pages': ('获准的公开商品网页', 'ready' if approved_pages() else 'unconfigured', '仅采集运营方配置并已获准的页面。'),
    }
