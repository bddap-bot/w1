package dev.w1.upload;

import android.app.Activity;
import android.hardware.Camera;
import android.os.Bundle;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.WindowManager;
import android.widget.Toast;
import com.google.zxing.ReaderException;
import java.util.Arrays;

@SuppressWarnings("deprecation")
public final class Scan extends Activity implements SurfaceHolder.Callback, Camera.PreviewCallback {
    private Camera camera;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        SurfaceView view = new SurfaceView(this);
        view.getHolder().addCallback(this);
        setContentView(view);
    }

    private void fail(String text) {
        Toast.makeText(this, text, Toast.LENGTH_LONG).show();
        finish();
    }

    @Override public void surfaceCreated(SurfaceHolder holder) {
        try {
            camera = Camera.open();
            Camera.Parameters p = camera.getParameters();
            if (p.getSupportedFocusModes().contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE))
                p.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            camera.setParameters(p);
            camera.setDisplayOrientation(90);
            camera.setPreviewDisplay(holder);
            camera.startPreview();
            camera.setOneShotPreviewCallback(this);
        } catch (Exception e) {
            fail("Could not open the rear camera");
        }
    }

    @Override public void onPreviewFrame(byte[] data, Camera source) {
        if (camera != source || isFinishing()) return;
        try {
            Camera.Size size = source.getParameters().getPreviewSize();
            byte[] key = Wire.scan(data, size.width, size.height);
            try {
                Owner.save(this, key);
                setResult(RESULT_OK);
                finish();
            } finally {
                Arrays.fill(key, (byte) 0);
            }
        } catch (ReaderException | IllegalArgumentException e) {
            source.setOneShotPreviewCallback(this);
        } catch (Exception e) {
            fail("Could not save enrollment. Keep the watch code visible.");
        }
    }

    @Override public void surfaceChanged(SurfaceHolder holder, int format, int w, int h) {}
    @Override public void surfaceDestroyed(SurfaceHolder holder) {
        if (camera != null) camera.release();
        camera = null;
    }
}
