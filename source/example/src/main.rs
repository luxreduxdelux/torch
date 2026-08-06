use raylib::prelude::*;

//================================================================

fn main() {
    // Create Raylib context.
    let (mut handle, thread) = raylib::init()
        .size(1024, 768)
        //.log_level(TraceLogLevel::LOG_NONE)
        .resizable()
        .title("Torch - Example")
        .build();
    handle.set_target_fps(60);

    let mut level: Option<Model> = None;

    let camera = Camera3D::perspective(Vector3::ONE * 4.0, Vector3::ZERO, Vector3::Y, 90.0);

    let shader = unsafe {
        handle
            .load_shader_from_memory(
                &thread,
                Some(include_str!("../lightmap.vs")),
                Some(include_str!("../lightmap.fs")),
            )
            .unwrap()
    };

    while !handle.window_should_close() {
        // Handle file dropping.
        if handle.is_file_dropped()
            && let Some(path) = handle.load_dropped_files().paths().first()
        {
            match handle.load_model(&thread, path) {
                Ok(ok) => {
                    let file = std::fs::read(path).unwrap();
                    let gltf = gltf::Gltf::from_slice(&file).unwrap();

                    let mut index = None;

                    for (i, material) in gltf.materials().enumerate() {
                        if let Some(name) = material.name()
                            && name == "torch_light_material"
                        {
                            index = Some(i);
                            break;
                        }
                    }

                    if let Some(index) = index {
                        let light_map = &ok.materials()[index + 1].maps()[0].texture;

                        for i in 0..ok.materialCount as usize {
                            let material =
                                unsafe { ok.materials.wrapping_add(i).as_mut().unwrap() };
                            material.shader = shader;

                            let map = unsafe {
                                material
                                    .maps
                                    .wrapping_add(MaterialMapIndex::MATERIAL_MAP_METALNESS as usize)
                                    .as_mut()
                                    .unwrap()
                            };
                            map.texture = *light_map;
                        }
                    }

                    level = Some(ok);
                }
                Err(error) => println!("{error:#?}"),
            }
        }

        //================================================================
        // 2D draw.
        //================================================================

        let mut draw = handle.begin_drawing(&thread);

        draw.clear_background(Color::WHITE);

        if level.is_none() {
            draw.draw_text(
                "Drag and drop a .GLB file onto the window.",
                8,
                8,
                30,
                Color::BLACK,
            );
        }

        //================================================================
        // 3D draw.
        //================================================================

        let mut draw = draw.begin_mode3D(camera);

        if let Some(level) = &level {
            draw.draw_model(level, Vector3::ZERO, 1.0, Color::WHITE);
        }
    }
}
