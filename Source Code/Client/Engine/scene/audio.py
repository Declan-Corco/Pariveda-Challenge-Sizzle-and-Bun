"""Positional audio updates and footsteps."""

from __future__ import annotations

from Engine.audio.footstep_materials import get_footstep_sound


class AudioMixin:
    def update_audio(self, camera):
        """Call once per frame from your main loop. Sound emitters
        themselves live on self.sound_manager - use
        scene.sound_manager.add_sound(...) to add one, not a method on
        Scene (see Modules/Audio/sound_manager.py)."""
        self.sound_manager.update(camera)

    def play_footstep_sound(self, material, position, volume=1.0):
        """One-shot footstep sample for `material` (see Modules/Audio/
        footstep_materials.py - falls back to
        footstep_materials.DEFAULT_FOOTSTEP_MATERIAL if material is
        None or unrecognized), played as a normal positional emitter
        through self.sound_manager - same distance falloff/panning
        every other 3D sound in the scene gets (see SoundManager.update),
        so footsteps attenuate with distance exactly like everything
        else rather than needing separate logic here.

        Intended to be driven by CharacterController.pop_footstep() -
        see app.py's main loop - once per footstep, not once per frame.
        loop=False means SoundManager.update automatically drops the
        emitter once playback finishes, so nothing here needs to track
        or manually destroy the sound afterward."""
        sound_path = get_footstep_sound(material)
        if sound_path is None:
            return None
        return self.sound_manager.add_sound(
            sound_path, position, volume=volume,
            min_distance=1.0, max_distance=12.0, loop=False,
        )
