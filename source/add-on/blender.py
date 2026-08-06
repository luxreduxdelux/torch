import ast
import bpy
from bpy_extras.io_utils import ExportHelper, ImportHelper
from bpy.props import StringProperty, BoolProperty, EnumProperty
from bpy.types import Operator

#================================================================
# Panel section.
#================================================================

class PanelMain(bpy.types.Panel):
    bl_label       = "Torch"
    bl_idname      = "torch.PanelMain"
    bl_space_type  = "VIEW_3D"
    bl_region_type = "UI"
    bl_category    = "Torch"

    def draw(self, context):
        layout = self.layout

        box = layout.box()
        box.label(text = "General", icon = "TOOL_SETTINGS")
        box.operator("torch.bake",  icon = "PLAY")

        row = box.row()
        row.prop(context.scene, "bake_preset")

        row.operator("torch.preset_insert", text = "", icon = "ADD")

        if context.scene.bake_preset != "DEFAULT":
            row.operator("torch.preset_remove", text = "", icon = "REMOVE")
            row.operator("torch.preset_save",   text = "", icon = "FILE_TICK")

        # TO-DO if bake_from is in COLLECTION mode:
        # user should be able to choose if they want to bake to an unique light-map texture for that collection rather than one single bake target
        # each collection would have its own bake target image for its object collection
        box.prop(context.scene, "bake_from")

        if context.scene.bake_from == "COLLECTION":
            box.prop(context.scene, "bake_target_collection")

        if not (context.scene.bake_from == "COLLECTION" and context.scene.bake_target_collection):
            box.prop(context.scene, "bake_target")

        box.prop(context.scene, "bake_resolution_x")
        box.prop(context.scene, "bake_resolution_y")
        box.prop(context.scene, "bake_assign")

        #================

        box = layout.box()
        box.label(text = "Bake Configuration", icon = "RENDER_STILL")
        box.prop(context.scene.cycles, "device")
        box.prop(context.scene.cycles, "bake_type")
        box.prop(context.scene.cycles, "samples")

        box.prop(context.scene.render.bake, "use_pass_direct")
        box.prop(context.scene.render.bake, "use_pass_indirect")

        if context.scene.cycles.bake_type == "DIFFUSE":
            box.prop(context.scene.render.bake, "use_pass_color")
        else:
            box.prop(context.scene.render.bake, "use_pass_diffuse")
            box.prop(context.scene.render.bake, "use_pass_glossy")
            box.prop(context.scene.render.bake, "use_pass_transmission")
            box.prop(context.scene.render.bake, "use_pass_emit")

        box.prop(context.scene.render.bake, "margin_type")
        box.prop(context.scene.render.bake, "margin")
        box.prop(context.scene.render.bake, "use_clear")

#================================================================
# Operator section.
#================================================================

def bake(context, image_name):
    UV_NAME          = "torch_UV"
    IMAGE_NODE_NAME  = "torch_image"

    #====

    scene               = bpy.context.scene
    scene.render.engine = 'CYCLES'

    #====

    image        = bpy.data.images.get(image_name)
    image_broken = (
        image is None or
        not image.has_data or
        len(image.pixels) == 0 or
        tuple(image.size) != (scene.bake_resolution_x, scene.bake_resolution_y)
    )

    if image_broken and image:
        print(f"[Torch] {image_name} is an invalid bake image. Recreating...")
        bpy.data.images.remove(image)

    if image_broken or image is None:
        image = bpy.data.images.new(
            name         = image_name,
            width        = scene.bake_resolution_x,
            height       = scene.bake_resolution_y,
            alpha        = False,
            float_buffer = False,
        )

    #====

    def get_bake_object_list(context):
        list = []

        if context.scene.bake_from == "SCENE":
            for object in context.scene.objects:
                if object.type == "MESH":
                    list.append(object)
        elif context.scene.bake_from == "COLLECTION":
            for object in context.collection.objects:
                if object.type == "MESH":
                    list.append(object)
        elif context.scene.bake_from == "OBJECT_SELECTION":
            for object in context.selected_objects:
                if object.type == "MESH":
                    list.append(object)

        return list

    prepared_objects = get_bake_object_list(context)

    for obj in prepared_objects:
        mesh = obj.data

        # Create/find UV map
        uv = mesh.uv_layers.get(UV_NAME)
        if uv is None:
            uv = mesh.uv_layers.new(name=UV_NAME)

        mesh.uv_layers.active = uv

        for slot in obj.material_slots:
            mat = slot.material
            if mat is None:
                continue

            mat.use_nodes = True
            nodes = mat.node_tree.nodes
            links = mat.node_tree.links

            img_node = nodes.get(IMAGE_NODE_NAME)

            if img_node is None or img_node.type != 'TEX_IMAGE':
                img_node       = nodes.new("ShaderNodeTexImage")
                img_node.name  = IMAGE_NODE_NAME
                img_node.label = IMAGE_NODE_NAME

            img_node.image = image
            nodes.active   = img_node

            uv_node = nodes.get(UV_NAME)
            if uv_node is None or uv_node.type != 'UVMAP':
                uv_node       = nodes.new("ShaderNodeUVMap")
                uv_node.name  = UV_NAME
                uv_node.label = UV_NAME

            uv_node.uv_map = UV_NAME

            while img_node.inputs["Vector"].links:
                links.remove(img_node.inputs["Vector"].links[0])

            links.new(
                uv_node.outputs["UV"],
                img_node.inputs["Vector"],
            )

    #====

    # TO-DO can ocassionally fail if there's no active object
    bpy.ops.object.mode_set(mode='OBJECT')

    bpy.ops.object.select_all(action='DESELECT')

    for obj in prepared_objects:
        obj.select_set(True)

    if prepared_objects:
        bpy.context.view_layer.objects.active = prepared_objects[0]

        bpy.ops.object.mode_set(mode='EDIT')

        bpy.ops.mesh.select_all(action='SELECT')

        bpy.ops.uv.lightmap_pack(
            PREF_CONTEXT='ALL_FACES',
        )

        bpy.ops.object.mode_set(mode='OBJECT')

    if scene.bake_assign != None:
        scene.bake_assign.select_set(False)

    #====

    bpy.ops.object.bake(type=scene.cycles.bake_type)

    #====

    if scene.bake_assign != None:
        material_name = image_name

        mat = bpy.data.materials.get(material_name)

        if mat is None:
            mat = bpy.data.materials.new(material_name)

        mat.use_nodes = True

        nodes = mat.node_tree.nodes
        links = mat.node_tree.links

        bsdf = nodes.get("Principled BSDF")

        tex_node = next(
            (node for node in nodes if node.type == "TEX_IMAGE"),
            None
        )

        if tex_node is None:
            tex_node = nodes.new("ShaderNodeTexImage")
            tex_node.name = "Base Color Texture"

        tex_node.image = image

        links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])

        if scene.bake_assign.type == "MESH":
            if mat.name not in scene.bake_assign.data.materials:
                scene.bake_assign.data.materials.append(mat)

class OperatorBake(Operator):
    """Bake a new light-map."""
    bl_idname    = "torch.bake"
    bl_label     = "Bake"

    def execute(self, context):
        def find_layer_collection(layer_collection, collection):
            if layer_collection.collection == collection:
                return layer_collection

            for child in layer_collection.children:
                result = find_layer_collection(child, collection)
                if result:
                    return result

            return None

        if context.scene.bake_from == "COLLECTION" and context.scene.bake_target_collection:
            for collection in bpy.data.collections:
                layer_collection = find_layer_collection(
                    bpy.context.view_layer.layer_collection,
                    collection,
                )

                if layer_collection:
                    bpy.context.view_layer.active_layer_collection = layer_collection
                    bake(context, f"torch_bake_{collection.name}")
        else:
            if context.scene.bake_target != None:
                bake(context, context.scene.bake_target.name)
            else:
                bake(context, "torch_bake")

        return {'FINISHED'}

#================================================================
# Import/Export section.
#================================================================

class OperatorPresetInsert(bpy.types.Operator):
    """Insert a new bake preset."""
    bl_idname = "torch.preset_insert"
    bl_label  = "Insert Preset"

    name: bpy.props.StringProperty(
        name        = "Preset Name",
        description = "The name of the new preset.",
        default     = "New Preset"
    )
    info: bpy.props.StringProperty(
        name        = "Preset Info",
        description = "The info of the new preset.",
        default     = "User-made preset."
    )

    def draw(self, context):
        self.layout.prop(self, "name")
        self.layout.prop(self, "info")

    def execute(self, context):
        TorchConfiguration.save_preset(
            context,
            self.name,
            self.info
        )

        return {'FINISHED'}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

class OperatorPresetRemove(bpy.types.Operator):
    """Remove the current bake preset."""
    bl_idname = "torch.preset_remove"
    bl_label  = "Remove Preset"

    def execute(self, context):
        if context.scene.bake_preset != "DEFAULT":
            TorchConfiguration.remove_preset(context)
            context.scene.bake_preset = "DEFAULT"

        return {'FINISHED'}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

class OperatorPresetSave(bpy.types.Operator):
    """Save the current bake preset."""
    bl_idname = "torch.preset_save"
    bl_label  = "Save Preset"

    def execute(self, context):
        data = TorchConfiguration.get_configuration()
        info = data[context.scene.bake_preset]["info"]

        TorchConfiguration.save_preset(
            context,
            info[1],
            info[2]
        )

        return {'FINISHED'}

class TorchConfiguration(bpy.types.AddonPreferences):
    bl_idname = __package__

    data: bpy.props.StringProperty(
        default = ""
    )

    def get_configuration():
        data = bpy.context.preferences.addons[__package__].preferences.data

        if data == "":
            return {
                "DEFAULT": {
                    "data": {
                        "device"            : "CPU",
                        "bake_type"         : "COMBINED",
                        "sample_count"      : 4096,
                        "pass_direct"       : True,
                        "pass_indirect"     : True,
                        "pass_color"        : True,
                        "pass_diffuse"      : True,
                        "pass_glossy"       : True,
                        "pass_transmission" : True,
                        "pass_emission"     : True,
                        "margin_type"       : "ADJACENT_FACES",
                        "margin_size"       : 16,
                        "image_clear"       : True,
                    },
                    "info": ("DEFAULT", "Default", "Default Blender bake configuration."),
                }
            }
        else:
            return ast.literal_eval(data)

    def set_configuration(data):
        bpy.context.preferences.addons[__package__].preferences.data = str(data)
        bpy.ops.wm.save_userpref()

    def load_preset(context):
        data = TorchConfiguration.get_configuration()
        data = data[context.scene.bake_preset]["data"]

        context.scene.cycles.device                     = data["device"]
        context.scene.cycles.bake_type                  = data["bake_type"]
        context.scene.cycles.samples                    = data["sample_count"]
        context.scene.render.bake.use_pass_direct       = data["pass_direct"]
        context.scene.render.bake.use_pass_indirect     = data["pass_indirect"]
        context.scene.render.bake.use_pass_color        = data["pass_color"]
        context.scene.render.bake.use_pass_diffuse      = data["pass_diffuse"]
        context.scene.render.bake.use_pass_glossy       = data["pass_glossy"]
        context.scene.render.bake.use_pass_transmission = data["pass_transmission"]
        context.scene.render.bake.use_pass_emit         = data["pass_emission"]
        context.scene.render.bake.margin_type           = data["margin_type"]
        context.scene.render.bake.margin                = data["margin_size"]
        context.scene.render.bake.use_clear             = data["image_clear"]

    def save_preset(context, name, info):
        data = TorchConfiguration.get_configuration()

        data[name.upper()] = {
            "data": {
                "device"            : context.scene.cycles.device,
                "bake_type"         : context.scene.cycles.bake_type,
                "sample_count"      : context.scene.cycles.samples,
                "pass_direct"       : context.scene.render.bake.use_pass_direct,
                "pass_indirect"     : context.scene.render.bake.use_pass_indirect,
                "pass_color"        : context.scene.render.bake.use_pass_color,
                "pass_diffuse"      : context.scene.render.bake.use_pass_diffuse,
                "pass_glossy"       : context.scene.render.bake.use_pass_glossy,
                "pass_transmission" : context.scene.render.bake.use_pass_transmission,
                "pass_emission"     : context.scene.render.bake.use_pass_emit,
                "margin_type"       : context.scene.render.bake.margin_type,
                "margin_size"       : context.scene.render.bake.margin,
                "image_clear"       : context.scene.render.bake.use_clear,
            },
            "info": (name.upper(), name, info)
        }

        TorchConfiguration.set_configuration(data)

    def remove_preset(context):
        data = TorchConfiguration.get_configuration()

        del data[context.scene.bake_preset]

        TorchConfiguration.set_configuration(data)

    def preset_call_back_list(self, context):
        data = TorchConfiguration.get_configuration()
        list = []

        for preset in data.values():
            list.append(preset["info"])

        return list

    def preset_call_back_update(self, context):
        TorchConfiguration.load_preset(context)

CLASS_LIST = [
    PanelMain,
    OperatorBake,
    OperatorPresetInsert,
    OperatorPresetRemove,
    OperatorPresetSave,
    TorchConfiguration
]

def register():
    for c in CLASS_LIST:
        bpy.utils.register_class(c)

    bpy.types.Scene.bake_resolution_x = bpy.props.IntProperty(
        name        = "Bake Resolution (X)",
        description = "Light-map image X resolution.",
        default     = 1024,
        min         = 128,
    )
    bpy.types.Scene.bake_resolution_y = bpy.props.IntProperty(
        name        = "Bake Resolution (Y)",
        description = "Light-map image Y resolution.",
        default     = 1024,
        min         = 128,
    )
    bpy.types.Scene.bake_from = bpy.props.EnumProperty(
        name        = "Bake From",
        description = "Bake the entire scene, active collection, or active object selection.",
        default     = "SCENE",
        items       = [
            ("SCENE",            "Scene",            "Bake the entire scene."),
            ("COLLECTION",       "Collection",       "Only bake the active collection."),
            ("OBJECT_SELECTION", "Object Selection", "Only bake the active object selection."),
        ]
    )
    bpy.types.Scene.bake_target_collection = bpy.props.BoolProperty(
        name        = "Bake Image For Each Collection",
        description = "Bake an individual light-map image for every single collection, independent of whether or not they are the active collection. Each new light-map image will use the name \"torch_bake_{collection_name}\".",
    )
    bpy.types.Scene.bake_target = bpy.props.PointerProperty(
        name        = "Bake Target",
        description = "Target light-map image. Optional, will use an image \"torch_bake\" if un-set.",
        type        = bpy.types.Image,
    )
    bpy.types.Scene.bake_preset = bpy.props.EnumProperty(
        name        = "Bake Preset",
        description = "Set a quick preset for baking.",
        default     = 0,
        items       = TorchConfiguration.preset_call_back_list,
        update      = TorchConfiguration.preset_call_back_update
    )
    bpy.types.Scene.bake_assign = bpy.props.PointerProperty(
        name        = "Assign Bake To Object",
        description = "Assign a light-map material to a target object, to guarantee that the material will be kept in the final export.",
        # TO-DO mesh only
        type        = bpy.types.Object
    )

def unregister():
    del bpy.types.Scene.bake_resolution_x
    del bpy.types.Scene.bake_resolution_y
    del bpy.types.Scene.bake_from
    del bpy.types.Scene.bake_target
    del bpy.types.Scene.bake_preset
    del bpy.types.Scene.bake_assign

    for c in CLASS_LIST:
        bpy.utils.unregister_class(c)