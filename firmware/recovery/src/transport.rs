//! One local byte stream. Remote clients must go through [crate::gatt].
//! Feed the signed header and then the exact payload, with no packet framing.

use crate::{begin, Error, Flash, Upload, HEADER};

enum State<'f, F> {
    Header(&'f mut F),
    Payload(Upload<'f, F>),
    Failed(Error),
}

/// Begin at offset zero. A failed, dropped or aborted session must restart from
/// the first byte. A successful finish hands a verified trial to the loader.
#[must_use]
pub struct Session<'f, F> {
    state: State<'f, F>,
    header: [u8; HEADER],
    received: usize,
    total: usize,
}

impl<'f, F: Flash> Session<'f, F> {
    /// Start an empty transfer. No flash operations occur yet.
    pub fn new(flash: &'f mut F) -> Self {
        Self {
            state: State::Header(flash),
            header: [0; HEADER],
            received: 0,
            total: 0,
        }
    }

    /// Accept one sequential write, including a fragment spanning the end of
    /// the signed header. Any error permanently closes this stream for writing.
    pub fn write(&mut self, bytes: &[u8]) -> Result<(), Error> {
        self.write_if(bytes, |_, _| Ok(()))
    }

    pub(crate) fn write_if(
        &mut self,
        bytes: &[u8],
        authorize: impl FnOnce(&F, &[u8; HEADER]) -> Result<(), Error>,
    ) -> Result<(), Error> {
        let state = core::mem::replace(&mut self.state, State::Failed(Error::Flash));
        match self.append(state, bytes, authorize) {
            Ok(state) => {
                self.state = state;
                Ok(())
            }
            Err(e) => {
                self.state = State::Failed(e);
                Err(e)
            }
        }
    }

    fn append(
        &mut self,
        state: State<'f, F>,
        mut bytes: &[u8],
        authorize: impl FnOnce(&F, &[u8; HEADER]) -> Result<(), Error>,
    ) -> Result<State<'f, F>, Error> {
        let mut upload = match state {
            State::Failed(e) => return Err(e),
            State::Payload(upload) => upload,
            State::Header(flash) => {
                let n = (HEADER - self.received).min(bytes.len());
                self.header[self.received..self.received + n].copy_from_slice(&bytes[..n]);
                self.received += n;
                if self.received < HEADER {
                    return Ok(State::Header(flash));
                }
                bytes = &bytes[n..];
                authorize(flash, &self.header)?;
                let upload = begin(flash, &self.header)?;
                self.total = HEADER + upload.remaining;
                upload
            }
        };
        upload.write(bytes)?;
        self.received += bytes.len();
        Ok(State::Payload(upload))
    }

    /// Nine bytes. Phase (0 header, 1 payload, 2 failed), then little-endian
    /// u32 received and total counts including the header. Total starts at zero.
    pub fn status(&self) -> [u8; 9] {
        let mut status = [0; 9];
        status[0] = match self.state {
            State::Header(_) => 0,
            State::Payload(_) => 1,
            State::Failed(_) => 2,
        };
        status[1..5].copy_from_slice(&(self.received as u32).to_le_bytes());
        status[5..].copy_from_slice(&(self.total as u32).to_le_bytes());
        status
    }

    /// End a complete stream and return the verification and commit result.
    pub fn finish(self) -> Result<(), Error> {
        match self.state {
            State::Header(_) => Err(Error::Length),
            State::Payload(upload) => upload.finish(),
            State::Failed(e) => Err(e),
        }
    }

    /// Disconnect without committing. An interrupted slot stays inactive.
    pub fn abort(self) {}
}
