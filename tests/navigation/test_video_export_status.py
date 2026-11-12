"""Validate the actual export-validation method without requiring installed ROS."""
import ast
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[2]


class VideoExportTests(unittest.TestCase):
    def test_exposure_stamp_wins_over_delayed_delivery(self):
        source=ast.parse((ROOT/'scripts/analysis/analyze_rosbags.py').read_text())
        method=next(n for n in source.body if isinstance(n,ast.FunctionDef) and n.name=='image_time_s')
        namespace=dict(Any=object)
        exec(compile(ast.Module(body=[method],type_ignores=[]),'actual_image_time','exec'),namespace)
        msg=SimpleNamespace(header=SimpleNamespace(stamp=SimpleNamespace(sec=12,nanosec=125000000)))
        self.assertEqual(namespace['image_time_s'](msg,321.),12.125)
        msg.header.stamp.sec=msg.header.stamp.nanosec=0
        self.assertEqual(namespace['image_time_s'](msg,321.),321.)

    def sink(self,folder):
        source=ast.parse((ROOT/'scripts/analysis/analyze_rosbags.py').read_text())
        cls=next(n for n in source.body if isinstance(n,ast.ClassDef) and n.name=='VideoSink')
        frames=[]
        writer=SimpleNamespace(write=lambda frame:frames.append(frame),isOpened=lambda:True)
        cv2=SimpleNamespace(VideoWriter_fourcc=lambda *args:0,VideoWriter=lambda *args:writer,
            resize=lambda frame,size:frame,cvtColor=lambda frame,code:frame,
            COLOR_BGR2GRAY=1,COLOR_GRAY2BGR=2,absdiff=lambda a,b:0.)
        namespace=dict(Path=Path,cv2=cv2,np=SimpleNamespace(ndarray=object,mean=lambda value:value))
        exec(compile(ast.Module(body=[cls],type_ignores=[]),'actual_video_sink','exec'),namespace)
        return namespace['VideoSink'](Path(folder),'camera',fps=10.),frames

    def test_export_duration_follows_simulated_time_with_missing_and_burst_frames(self):
        with tempfile.TemporaryDirectory() as folder:
            sink,frames=self.sink(folder)
            frame=SimpleNamespace(ndim=3,shape=(2,2,3))
            for stamp in (0.,.05,.1,.15,.2,2.2):
                sink.write(frame,stamp)
            self.assertEqual(sink.frames,23)
            self.assertEqual(len(frames),23)
            self.assertLessEqual(abs(sink.frames/sink.target_fps-2.2),1/sink.target_fps+1e-9)

    def test_extra_frames_in_one_simulated_interval_do_not_extend_video(self):
        with tempfile.TemporaryDirectory() as folder:
            sink,frames=self.sink(folder)
            for stamp in (0.,.01,.02,.03,.1):
                sink.write(SimpleNamespace(ndim=3,shape=(2,2,3)),stamp)
            self.assertEqual(sink.frames,2)

    def validator(self,readable):
        source=ast.parse((ROOT/'scripts/analysis/analyze_rosbags.py').read_text())
        cls=next(n for n in source.body if isinstance(n,ast.ClassDef) and n.name=='BagAnalyzer')
        method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='validate_video')
        class Capture:
            remaining=readable
            def read(self):
                if self.remaining:
                    self.remaining-=1
                    return True,object()
                return False,None
            def release(self):pass
        namespace=dict(cv2=SimpleNamespace(VideoCapture=lambda _:Capture()),json=json)
        exec(compile(ast.Module(body=[method],type_ignores=[]),'actual_validate_video','exec'),namespace)
        return namespace['validate_video']

    def analyzer(self,folder):
        return SimpleNamespace(export_video=True,video_topic='/camera/color/image_raw',export_dir=Path(folder),
            video_sinks={'/camera/color/image_raw':SimpleNamespace(frames=2,path=Path(folder)/'video.mp4',changed_frames=0)},
            local_position=SimpleNamespace(count=20,distance_3d=10.),
            navigation_position=SimpleNamespace(count=20,distance_3d=0.))

    def test_static_readable_video_is_exported_with_physical_motion_warning(self):
        with tempfile.TemporaryDirectory() as folder:
            self.validator(2)(self.analyzer(folder))
            report=json.loads((Path(folder)/'video_quality.json').read_text())
            self.assertTrue(report['encoded_video_valid'])
            self.assertEqual(report['warning'],'stationary_camera_and_vehicle')

    def test_truncated_video_still_fails_encoding_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(SystemExit,'1 readable frames'):
                self.validator(1)(self.analyzer(folder))

    def test_missing_images_is_an_export_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            a=self.analyzer(folder);a.video_sinks={}
            with self.assertRaisesRegex(SystemExit,'no decodable frames'):
                self.validator(0)(a)


if __name__=='__main__':unittest.main()
