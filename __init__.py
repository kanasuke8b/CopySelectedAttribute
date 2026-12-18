# -*- coding: utf-8 -*-
def classFactory(iface):
    from .copy_selected_attribute import CopySelectedAttribute
    return CopySelectedAttribute(iface)
