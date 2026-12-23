from theme1.page_builder import set_managed_page_context


def get_context(context):
    return set_managed_page_context(context, "shipping_and_returns")
