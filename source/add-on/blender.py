from . import general

#================================================================

import bpy
from bpy_extras.io_utils import ExportHelper, ImportHelper
from bpy.props import StringProperty, BoolProperty, EnumProperty
from bpy.types import Operator

#================================================================
# Panel section.
#================================================================

class PanelMain(bpy.types.Panel):
    bl_label       = "Torch"
    bl_idname      = "PanelMain"
    bl_space_type  = "VIEW_3D"
    bl_region_type = "UI"
    bl_category    = "Torch"

    def draw(self, context):
        layout = self.layout

        box = layout.box()
        box.label(text = "General", icon = "TOOL_SETTINGS")

#================================================================
# Operator section.
#================================================================

#================================================================
# Import/Export section.
#================================================================

#================================================================

CLASS_LIST = [
    PanelMain,
]

def register():
    for c in CLASS_LIST:
        bpy.utils.register_class(c)

def unregister():
    for c in CLASS_LIST:
        bpy.utils.unregister_class(c)