using UnityEngine;

namespace SceneLab.V3.Episode
{
    public sealed class ContactForwarderV3 : MonoBehaviour
    {
        private ContactLoggerV3 _logger;

        private void Awake()
        {
            _logger = GetComponentInParent<ContactLoggerV3>();
        }

        private void OnCollisionEnter(Collision collision)
        {
            _logger?.Record(collision, "begin", _logger.EpisodeTime);
            _logger?.Track(collision, _logger.EpisodeTime);
        }

        // A pair already touching when the logger opened never raised a logged `begin` (the engine
        // fired it before the run): the first stay of an unseen pair logs it, so a body that starts
        // in contact (wheels on the ground, an object on a table) is in the stream.
        private void OnCollisionStay(Collision collision)
        {
            _logger?.RecordIfUnseen(collision, _logger.EpisodeTime);
            _logger?.Track(collision, _logger.EpisodeTime);
        }

        private void OnCollisionExit(Collision collision)
        {
            _logger?.Record(collision, "end", _logger.EpisodeTime);
        }
    }
}
